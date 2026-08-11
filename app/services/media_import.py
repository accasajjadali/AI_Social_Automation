"""Contracts for the staged, local-only media import workflow."""
from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import tempfile

from app.database.models import MediaAsset
from app.media.files import AUDIO, IMAGE, VIDEO, MediaFileError, MediaFileUnreadableError, classify_media_type, hash_file, validate_local_file
from app.media.probes import MediaMetadataProbe, MediaProbeError, MediaProbeResult
from app.repositories.media_assets import MediaAssetRepository
from sqlalchemy.exc import SQLAlchemyError


class MediaImportError(Exception):
    """Base error for media import operations."""


class MediaImportValidationError(MediaImportError):
    """Raised when media import input is invalid."""


class MediaImportProbeError(MediaImportError):
    """Raised when media metadata probing cannot complete."""


class MediaImportPersistenceError(MediaImportError):
    """Raised when a media asset cannot be persisted."""


class MediaImportConstructionError(MediaImportError):
    """Raised when an unsaved media asset cannot be constructed."""


class MediaImportHashError(MediaImportError):
    """Raised when source content hashing cannot complete."""


class MediaImportStorageError(MediaImportError):
    """Raised when managed-storage destination planning cannot complete."""


@dataclass(frozen=True)
class MediaImportResult:
    asset: MediaAsset | None
    created: bool
    probe_result: MediaProbeResult
    warnings: tuple[str, ...]
    duplicate: bool = False
    planned_destination: Path | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.created, bool):
            raise TypeError("created must be a boolean")
        if not isinstance(self.duplicate, bool):
            raise TypeError("duplicate must be a boolean")
        object.__setattr__(self, "warnings", tuple(self.warnings))


class MediaImportService:
    """Dependency-injected import service; implementation begins in Phase 5B."""

    def __init__(
        self,
        repository: MediaAssetRepository,
        metadata_probe: MediaMetadataProbe,
        managed_storage_root: Path,
        workspace_id: str,
    ) -> None:
        if not isinstance(repository, MediaAssetRepository):
            raise TypeError("repository must be a MediaAssetRepository")
        if not isinstance(metadata_probe, MediaMetadataProbe):
            raise TypeError("metadata_probe must implement MediaMetadataProbe")
        if not isinstance(managed_storage_root, Path):
            raise TypeError("managed_storage_root must be a pathlib.Path")
        if not isinstance(workspace_id, str) or not workspace_id.strip():
            raise TypeError("workspace_id must be a non-empty string")
        try:
            if managed_storage_root.exists() and not managed_storage_root.is_dir():
                raise MediaImportStorageError("managed_storage_root must be a directory")
            root = managed_storage_root.absolute()
        except OSError as error:
            raise MediaImportStorageError("managed_storage_root could not be inspected") from error
        self._repository = repository
        self._metadata_probe = metadata_probe
        self._managed_storage_root = root
        self._workspace_id = workspace_id

    @property
    def repository(self) -> MediaAssetRepository:
        return self._repository

    @property
    def metadata_probe(self) -> MediaMetadataProbe:
        return self._metadata_probe

    @property
    def managed_storage_root(self) -> Path:
        return self._managed_storage_root

    def _plan_managed_destination(self, content_hash: str, extension: str) -> Path:
        try:
            if not re.fullmatch(r"[0-9a-f]{64}", content_hash):
                raise ValueError("content hash must be a lowercase SHA-256 digest")
            if not re.fullmatch(r"\.[a-z0-9]+", extension):
                raise ValueError("extension must be normalized")
            destination = self._managed_storage_root / "media" / content_hash[:2] / f"{content_hash}{extension}"
            destination.absolute().relative_to(self._managed_storage_root)
            return destination.absolute()
        except (OSError, ValueError) as error:
            raise MediaImportStorageError("managed storage destination planning failed") from error

    def _destination_matches(self, destination: Path, expected_hash: str) -> bool:
        if not destination.is_file():
            raise MediaImportStorageError("managed storage destination is not a regular file")
        try:
            return hash_file(destination).hex_digest == expected_hash
        except (MediaFileError, OSError, ValueError) as error:
            raise MediaImportStorageError("managed storage destination could not be verified") from error

    def _materialize_managed_file(self, source: Path, destination: Path, expected_hash: str) -> bool:
        temporary_path: Path | None = None
        try:
            if destination.exists():
                if self._destination_matches(destination, expected_hash):
                    return False
                raise MediaImportStorageError("managed storage destination conflicts with different content")
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=destination.parent, prefix=".media-import-", suffix=".tmp", delete=False
            ) as temporary_handle:
                temporary_path = Path(temporary_handle.name)
                with source.open("rb") as source_handle:
                    shutil.copyfileobj(source_handle, temporary_handle, length=1024 * 1024)
            if not self._destination_matches(temporary_path, expected_hash):
                raise MediaImportStorageError("managed storage copy verification failed")
            if destination.exists():
                if self._destination_matches(destination, expected_hash):
                    temporary_path.unlink()
                    return False
                raise MediaImportStorageError("managed storage destination conflicts with different content")
            temporary_path.rename(destination)
            temporary_path = None
            return True
        except MediaImportStorageError:
            raise
        except (OSError, shutil.Error, ValueError) as error:
            raise MediaImportStorageError("managed storage copy failed") from error
        finally:
            if temporary_path is not None:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    pass

    def _validate_source(self, source: Path | str) -> Path:
        if not isinstance(source, (Path, str)):
            raise MediaImportValidationError("A source path is required")
        if isinstance(source, str) and not source.strip():
            raise MediaImportValidationError("A source path is required")
        try:
            path = validate_local_file(source)
        except (MediaFileError, OSError) as error:
            cause = error.__cause__ if isinstance(error, MediaFileUnreadableError) and error.__cause__ else error
            raise MediaImportValidationError(str(error)) from cause
        if path.suffix.lower() not in VIDEO | IMAGE | AUDIO:
            raise MediaImportValidationError(f"Unsupported media file extension: {path}")
        return path

    def import_file(self, source: Path | str) -> MediaImportResult:
        path = self._validate_source(source)
        try:
            probe_result = self._metadata_probe.probe(path)
        except (MediaProbeError, OSError, ValueError, RuntimeError, TypeError, AttributeError) as error:
            raise MediaImportProbeError(f"Metadata probing failed for media source: {path}") from error
        if not isinstance(probe_result, MediaProbeResult):
            raise MediaImportProbeError(f"Metadata probing returned an invalid result for media source: {path}")
        try:
            metadata = probe_result.metadata
            asset = MediaAsset(
                workspace_id=self._workspace_id,
                media_type=classify_media_type(path),
                source_path=str(path),
                canonical_path=str(path),
                filename=path.name,
                extension=path.suffix.lower(),
                mime_type=None,
                file_size_bytes=path.stat().st_size,
                duration_seconds=metadata.duration_seconds,
                width=metadata.width,
                height=metadata.height,
                frame_rate=metadata.frame_rate,
                video_codec=metadata.video_codec,
                audio_codec=metadata.audio_codec,
                audio_sample_rate=metadata.audio_sample_rate,
                audio_channels=metadata.audio_channels,
                bit_rate=metadata.bit_rate,
                format_name=metadata.format_name,
            )
        except (OSError, ValueError, TypeError, AttributeError) as error:
            raise MediaImportConstructionError(f"Media asset construction failed for media source: {path}") from error
        try:
            digest = hash_file(path)
        except (MediaFileError, OSError, ValueError) as error:
            cause = error.__cause__ if isinstance(error, MediaFileUnreadableError) and error.__cause__ else error
            raise MediaImportHashError(f"Media content hashing failed for media source: {path}") from cause
        asset.content_hash = digest.hex_digest
        asset.hash_algorithm = digest.algorithm
        try:
            existing = self._repository.get_by_content_hash(asset.workspace_id, digest.hex_digest)
        except (SQLAlchemyError, OSError, ValueError, RuntimeError, TypeError, AttributeError) as error:
            raise MediaImportPersistenceError(f"Media duplicate lookup failed for media source: {path}") from error
        if existing is not None:
            return MediaImportResult(
                asset=existing,
                created=False,
                probe_result=probe_result,
                warnings=probe_result.warnings,
                duplicate=True,
            )
        destination = self._plan_managed_destination(digest.hex_digest, asset.extension)
        copied_by_this_import = self._materialize_managed_file(path, destination, digest.hex_digest)
        try:
            persisted_asset = self._repository.create_asset(asset)
        except (SQLAlchemyError, OSError, ValueError, RuntimeError, TypeError, AttributeError) as error:
            if copied_by_this_import:
                try:
                    destination.unlink(missing_ok=True)
                except OSError:
                    pass
            raise MediaImportPersistenceError(f"Media asset persistence failed for media source: {path}") from error
        return MediaImportResult(
            asset=persisted_asset,
            created=True,
            probe_result=probe_result,
            warnings=probe_result.warnings,
            duplicate=False,
            planned_destination=destination,
        )
