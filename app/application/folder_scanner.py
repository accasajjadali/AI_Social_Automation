"""Read-only, deterministic source-folder scanning for explicit mappings."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from app.application.folder_routing import MappingSourceFile


@dataclass(frozen=True)
class MappingScanResult:
    mapping_id: str
    discovered: int = 0
    existing: int = 0
    skipped: tuple[str, ...] = ()
    error: str | None = None


class FolderScanService:
    """No-write source inspection except durable mapping-local discovery rows."""
    def __init__(self, routing_repository, supported_extensions: tuple[str, ...], probe=None):
        self.repository = routing_repository
        self.extensions = frozenset(item.casefold() for item in supported_extensions); self.probe = probe

    @staticmethod
    def _skip(path: Path) -> str | None:
        name = path.name.casefold()
        if name.startswith(".") or name.startswith("~") or name.endswith((".part", ".tmp", ".crdownload", ".download")):
            return "temporary or hidden file"
        return None

    @staticmethod
    def _fingerprint(path: Path) -> str | None:
        try:
            before = path.stat()
            if before.st_size <= 0:
                return None
            digest = sha256()
            with path.open("rb") as source:
                for block in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(block)
            after = path.stat()
        except OSError:
            return None
        if before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
            return None
        return f"sha256:{digest.hexdigest()}:{before.st_size}:{before.st_mtime_ns}"

    def scan_mapping(self, workspace_id: str, mapping_id: str) -> MappingScanResult:
        mapping = self.repository.get_mapping(workspace_id, mapping_id)
        if mapping is None or not mapping.enabled:
            return MappingScanResult(mapping_id, error="Mapping is paused or unavailable.")
        folder = self.repository.get_folder(workspace_id, mapping.source_folder_id)
        if folder is None or not folder.is_active:
            return MappingScanResult(mapping_id, error="Source folder is unavailable.")
        root = Path(folder.canonical_path)
        try:
            if not root.is_dir(): return MappingScanResult(mapping_id, error="Source folder is unavailable.")
            paths = sorted((item for item in root.iterdir() if item.is_file()), key=lambda item: (item.name.casefold(), str(item).casefold()))
        except OSError:
            return MappingScanResult(mapping_id, error="Source folder could not be scanned.")
        discovered=existing=0; skipped=[]
        known = {item.source_fingerprint for item in self.repository.list_source_files(workspace_id, mapping_id)}
        tracking = mapping.configuration.get("source_tracking", {})
        activated_at = None
        if isinstance(tracking, dict) and tracking.get("mode") == "new_only":
            try:
                activated_at = datetime.fromisoformat(
                    str(tracking.get("activated_at", "")).replace("Z", "+00:00")
                )
                if activated_at.tzinfo is None:
                    activated_at = activated_at.replace(tzinfo=timezone.utc)
                else:
                    activated_at = activated_at.astimezone(timezone.utc)
            except (TypeError, ValueError):
                activated_at = None
        for path in paths:
            reason=self._skip(path)
            if reason or path.suffix.casefold() not in self.extensions:
                skipped.append(f"{path.name}: {reason or 'unsupported file'}"); continue
            fingerprint=self._fingerprint(path)
            if fingerprint is None:
                skipped.append(f"{path.name}: file is incomplete or unreadable"); continue
            if fingerprint in known:
                existing += 1; continue
            if activated_at is not None:
                first_seen = self.repository.source_fingerprint_first_seen(
                    workspace_id, mapping.source_folder_id, fingerprint
                )
                if first_seen is not None:
                    if first_seen.tzinfo is None:
                        first_seen = first_seen.replace(tzinfo=timezone.utc)
                    else:
                        first_seen = first_seen.astimezone(timezone.utc)
                    if first_seen < activated_at:
                        existing += 1
                        continue
            item=MappingSourceFile(__import__("uuid").uuid4().hex, workspace_id, mapping_id, fingerprint, str(path))
            stored=self.repository.get_or_create_source_file(item)
            if stored.id == item.id: discovered += 1
            else: existing += 1
            if self.probe is not None:
                try:
                    result=self.probe.probe(path); metadata=result.metadata
                    values={name:getattr(metadata,name) for name in metadata.__dataclass_fields__}
                    eligible="eligible" if result.metadata_complete and metadata.width and metadata.height and metadata.video_codec else "degraded"
                    self.repository.record_probe(workspace_id, stored.id, values, eligible)
                except Exception:
                    self.repository.record_probe(workspace_id, stored.id, {}, "ineligible", "media_probe_failed")
        return MappingScanResult(mapping_id, discovered, existing, tuple(skipped))

    def scan_enabled(self, workspace_id: str) -> tuple[MappingScanResult, ...]:
        return tuple(self.scan_mapping(workspace_id, item.id) for item in self.repository.list_mappings(workspace_id) if item.enabled)
