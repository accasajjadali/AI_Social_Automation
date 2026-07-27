"""READY-folder video scanning with SHA-256 duplicate protection."""
from pathlib import Path
from uuid import uuid4
from app.domain.models import ContentAsset
from app.security.hashing import sha256_file


VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".mkv", ".avi", ".webm"})


class ContentIngestor:
    def __init__(self, asset_repository, manifest_store, audit_log, storage_root: Path, extensions: list[str]) -> None:
        self.asset_repository = asset_repository
        self.manifest_store = manifest_store
        self.audit_log = audit_log
        self.storage_root = storage_root
        self.extensions = {value.lower() for value in extensions}

    def scan_ready(self, workspace, project) -> list[ContentAsset]:
        ready_dir = self._ready_dir(workspace, project)
        ready_dir.mkdir(parents=True, exist_ok=True)
        scanned: list[ContentAsset] = []
        for source in sorted(ready_dir.iterdir()):
            if source.is_file() and source.suffix.lower() in VIDEO_EXTENSIONS:
                try:
                    scanned.append(self.ingest_ready(source, workspace, project))
                except ValueError as error:
                    if not str(error).startswith("Duplicate content"):
                        raise
        return scanned

    def ingest_ready(self, source: Path, workspace, project) -> ContentAsset:
        ready_dir = self._ready_dir(workspace, project)
        if not source.is_file():
            raise FileNotFoundError(source)
        if source.resolve().parent != ready_dir.resolve():
            raise ValueError("Videos can be imported only from the niche READY folder.")
        if source.suffix.lower() not in self.extensions:
            raise ValueError("Only video files can be imported.")
        digest = sha256_file(source)
        if self.asset_repository.find_by_sha256(digest, project.id):
            raise ValueError(f"Duplicate content detected (SHA-256 {digest}).")
        asset = ContentAsset(id=str(uuid4()), workspace_id=workspace.id, project_id=project.id, ready_path=str(source.resolve()), sha256=digest, media_type=source.suffix.lower().lstrip("."))
        self.asset_repository.add(asset)
        self.manifest_store.write(asset)
        self.audit_log.record("content.scanned", asset.id, {"sha256": digest, "state": asset.state.value}, workspace_id=workspace.id, project_id=project.id)
        return asset

    def _ready_dir(self, workspace, project) -> Path:
        return self.storage_root / workspace.slug / "projects" / project.slug / "READY"
