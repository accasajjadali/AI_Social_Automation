"""Deterministic local rendering from one persisted approved video review."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile

from app.application.folder_routing import DerivedFolderOutput


SAFE_OPERATIONS = frozenset({"transcode_h264", "scale_crop_vertical_1080x1920", "remove_audio", "faststart"})


class ApprovedReviewRenderError(ValueError): pass


def _sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Hash large rendered outputs without loading the complete video into memory."""
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class ApprovedReviewRenderPlan:
    id: str
    workspace_id: str
    mapping_id: str
    source_file_id: str
    source_fingerprint: str
    hook: str
    editing_guidance: str
    operations: tuple[str, ...]

    def mapping(self):
        return {"version": 1, "id": self.id, "workspace_id": self.workspace_id,
            "mapping_id": self.mapping_id, "source_file_id": self.source_file_id,
            "source_fingerprint": self.source_fingerprint, "hook": self.hook,
            "editing_guidance": self.editing_guidance, "operations": list(self.operations)}


def build_approved_review_plan(workspace_id, mapping_id, source, review):
    if review is None or not review.approved or review.source_fingerprint != source.source_fingerprint:
        raise ApprovedReviewRenderError("A current approved video review is required before rendering.")
    guidance = review.draft.edit_guidance.casefold()
    operations = ["transcode_h264", "scale_crop_vertical_1080x1920"]
    if any(word in guidance for word in ("mute", "silent", "remove audio")): operations.append("remove_audio")
    if any(word in guidance for word in ("fast start", "web optimized", "web-optimized")): operations.append("faststart")
    canonical = {"workspace_id": workspace_id, "mapping_id": mapping_id, "source_file_id": source.id,
        "source_fingerprint": source.source_fingerprint, "hook": review.draft.hook,
        "editing_guidance": review.draft.edit_guidance, "operations": operations}
    identifier = sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:40]
    return ApprovedReviewRenderPlan(identifier, workspace_id, mapping_id, source.id, source.source_fingerprint,
        review.draft.hook, review.draft.edit_guidance, tuple(operations))


class ApprovedReviewRenderService:
    def __init__(self, repository, routing, reviews, output_root, *, ffmpeg="ffmpeg", runner=subprocess.run, timeout_seconds=600):
        if timeout_seconds <= 0: raise ValueError("A positive render timeout is required.")
        self.repository, self.routing, self.reviews = repository, routing, reviews
        self.output_root, self.ffmpeg, self.runner, self.timeout = Path(output_root).resolve(), ffmpeg, runner, timeout_seconds

    def status(self, workspace_id, mapping_id, source_file_id):
        return self.repository.latest(workspace_id, mapping_id, source_file_id)

    def current_completed(self, workspace_id, mapping_id, source_file_id):
        """Return only the completed render for the current persisted approval."""
        mapping = self.routing.get_mapping(workspace_id, mapping_id)
        source = next(
            (
                item
                for item in self.routing.list_source_files(workspace_id, mapping_id)
                if item.id == source_file_id
            ),
            None,
        )
        if mapping is None or source is None:
            return None
        review = self.reviews.get(workspace_id, mapping_id, source_file_id)
        try:
            plan = build_approved_review_plan(
                workspace_id, mapping_id, source, review
            )
        except ApprovedReviewRenderError:
            return None
        record = self.repository.get(
            workspace_id, mapping_id, source_file_id, plan.id
        )
        if (
            record is None
            or record.status != "completed"
            or not record.output_hash
            or not Path(record.output_path).is_file()
        ):
            return None
        return record

    def render(self, workspace_id, mapping_id, source_file_id, *, progress=None):
        mapping = self.routing.get_mapping(workspace_id, mapping_id)
        source = next((item for item in self.routing.list_source_files(workspace_id, mapping_id) if item.id == source_file_id), None)
        if mapping is None or source is None: raise ApprovedReviewRenderError("The selected video is unavailable for local rendering.")
        review = self.reviews.get(workspace_id, mapping_id, source_file_id)
        plan = build_approved_review_plan(workspace_id, mapping_id, source, review)
        destination = self.output_root / workspace_id / mapping_id / f"{plan.id}.mp4"
        existing = self.repository.get(workspace_id, mapping_id, source_file_id, plan.id)
        if existing and existing.status == "completed" and Path(existing.output_path).is_file(): return existing
        record = self.repository.begin(plan, destination, review.updated_at)
        destination.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary_name = tempfile.mkstemp(prefix=".approved-render-", suffix=".mp4", dir=destination.parent); os.close(fd)
        temporary = Path(temporary_name)
        arguments = self._arguments(plan, Path(source.source_path).resolve(), temporary)
        try:
            self.repository.progress(record.id, 10); progress and progress(10)
            completed = self.runner(arguments, shell=False, capture_output=True, text=True, timeout=self.timeout, check=False)
            if completed.returncode != 0 or not temporary.is_file() or temporary.stat().st_size == 0:
                raise ApprovedReviewRenderError("FFmpeg did not create a valid local output.")
            self.repository.progress(record.id, 90); progress and progress(90)
            os.replace(temporary, destination)
            digest = _sha256_file(destination)
            output = DerivedFolderOutput(plan.id, workspace_id, mapping_id, source_file_id, str(destination), digest, "rendered")
            if not any(item.id == plan.id for item in self.routing.list_outputs(workspace_id, mapping_id)):
                self.routing.create_output(output)
            result = self.repository.complete(record.id, digest); progress and progress(100)
            return result
        except Exception as error:
            temporary.unlink(missing_ok=True)
            destination.unlink(missing_ok=True)
            self.repository.fail(record.id, "local_render_failed")
            raise ApprovedReviewRenderError("Approved video rendering did not complete safely.") from error

    def _arguments(self, plan, source, destination):
        if any(item not in SAFE_OPERATIONS for item in plan.operations): raise ApprovedReviewRenderError("The render plan contains an unsupported operation.")
        args = [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(source)]
        args += ["-map_metadata", "-1", "-metadata", f"comment={plan.hook}"]
        if "scale_crop_vertical_1080x1920" in plan.operations: args += ["-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1"]
        if "remove_audio" in plan.operations: args += ["-an"]
        else: args += ["-c:a", "aac", "-b:a", "192k"]
        args += ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p"]
        if "faststart" in plan.operations: args += ["-movflags", "+faststart"]
        args += [str(destination)]
        return tuple(args)
