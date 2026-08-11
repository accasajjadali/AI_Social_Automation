"""JSON manifests complement, but do not replace, SQLite operational records."""
import json
from pathlib import Path
from app.domain.models import ContentAsset


class ManifestStore:
    def __init__(self, storage_root: Path, version: int, projects) -> None:
        self.storage_root, self.version, self.projects = storage_root, version, projects

    def write(self, asset: ContentAsset) -> Path:
        project = self.projects.by_id(asset.project_id)
        metadata_dir = self.storage_root / project.workspace_slug / "projects" / project.slug / "METADATA"
        metadata_dir.mkdir(parents=True, exist_ok=True)
        target = metadata_dir / f"{Path(asset.ready_path).stem}.json"
        payload = {"manifest_version": self.version, "content_id": asset.id, "workspace_id": asset.workspace_id, "project_id": asset.project_id, "workspace_slug": project.workspace_slug, "project_slug": project.slug, "original_filename": Path(asset.ready_path).name, "lifecycle_status": asset.state.value, "checksum": asset.sha256, "created_timestamp": asset.created_at.isoformat(), "updated_timestamp": asset.created_at.isoformat()}
        target.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return target
