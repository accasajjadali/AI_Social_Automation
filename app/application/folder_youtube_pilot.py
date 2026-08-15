"""Prepare one exact approved folder render for a private YouTube pilot."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path


class FolderYouTubePilotError(ValueError):
    """Sanitized pilot-preparation failure."""


class FolderYouTubePilotPreparationService:
    """Persist private upload intent without queueing, credentials, or Google calls."""

    def __init__(
        self,
        *,
        workspace_id,
        routing,
        reviews,
        renderer,
        render_scheduler,
        accounts,
        uploads,
        settings,
    ):
        self.workspace_id = workspace_id
        self.routing = routing
        self.reviews = reviews
        self.renderer = renderer
        self.render_scheduler = render_scheduler
        self.accounts = accounts
        self.uploads = uploads
        self.settings = settings

    def status(self, mapping_id: str, source_file_id: str):
        schedule = self.render_scheduler.status(mapping_id, source_file_id)
        if schedule is None:
            return None
        return self.uploads.find_schedule_identity(
            self.workspace_id, self._identity(schedule.id)
        )

    def prepare(self, mapping_id: str, source_file_id: str):
        mapping = self.routing.get_mapping(self.workspace_id, mapping_id)
        if mapping is None or not mapping.enabled or mapping.platform.value != "youtube":
            raise FolderYouTubePilotError(
                "An enabled YouTube folder mapping is required."
            )
        source = next(
            (
                item
                for item in self.routing.list_source_files(
                    self.workspace_id, mapping_id
                )
                if item.id == source_file_id
            ),
            None,
        )
        review = self.reviews.get(
            self.workspace_id, mapping_id, source_file_id
        )
        render = self.renderer.current_completed(
            self.workspace_id, mapping_id, source_file_id
        )
        schedule = self.render_scheduler.status(mapping_id, source_file_id)
        account = self.accounts.get(self.workspace_id, mapping.account_id)
        if source is None or review is None or not review.approved:
            raise FolderYouTubePilotError(
                "A current approved video review is required."
            )
        if review.source_fingerprint != source.source_fingerprint or render is None:
            raise FolderYouTubePilotError(
                "A current completed approved render is required."
            )
        if schedule is None or schedule.state != "pending":
            raise FolderYouTubePilotError(
                "Assign the rendered video to a future local schedule first."
            )
        if (
            account is None
            or account.platform != "youtube"
            or account.id != mapping.account_id
            or account.account_identifier != mapping.destination_identity
            or account.status != "connected"
            or not isinstance(account.channel_id, str)
            or not account.channel_id.strip()
        ):
            raise FolderYouTubePilotError(
                "The connected YouTube channel does not match this mapping."
            )
        output = Path(render.output_path)
        if not output.is_file() or output.stat().st_size <= 0:
            raise FolderYouTubePilotError(
                "The approved rendered video file is unavailable."
            )

        identity = self._identity(schedule.id)
        existing = self.uploads.find_schedule_identity(
            self.workspace_id, identity
        )
        if existing is not None:
            return existing

        draft = review.draft
        description = draft.description.strip()
        hashtags = " ".join(draft.hashtags)
        if hashtags:
            description = f"{description}\n\n{hashtags}".strip()
        tags = []
        for value in (*draft.tags, *draft.hashtags):
            clean = value.lstrip("#").strip()
            if clean and clean not in tags:
                tags.append(clean)

        return self.uploads.create(
            workspace_id=self.workspace_id,
            project_id=None,
            social_account_id=mapping.account_id,
            job_id=None,
            schedule_id=identity,
            local_video_path=str(output),
            local_thumbnail_path=None,
            thumbnail_status="not_requested",
            playlist_ids_json="[]",
            playlist_results_json="{}",
            title=draft.title.strip(),
            description=description,
            tags_json=json.dumps(tags),
            category_id=self.settings.youtube_default_category_id,
            privacy_status="private",
            upload_status="pending",
            upload_progress=0,
            file_size_bytes=output.stat().st_size,
            attempt_count=0,
            max_attempts=self.settings.youtube_upload_max_attempts,
        )

    @staticmethod
    def _identity(schedule_id: str) -> str:
        return "fp-" + sha256(schedule_id.encode("utf-8")).hexdigest()[:32]
