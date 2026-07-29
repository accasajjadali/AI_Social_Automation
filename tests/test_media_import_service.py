from dataclasses import FrozenInstanceError
from hashlib import sha256
from pathlib import Path

import pytest

from app.database.models import MediaAsset
from app.media.probes import MediaMetadata, MediaProbeError, MediaProbeResult
from app.repositories.media_assets import MediaAssetRepository
from app.services.media_import import (
    MediaImportError,
    MediaImportConstructionError,
    MediaImportHashError,
    MediaImportStorageError,
    MediaImportPersistenceError,
    MediaImportProbeError,
    MediaImportResult,
    MediaImportService,
    MediaImportValidationError,
)


TEST_STORAGE_ROOT = Path(__file__).parent / "planned-media-storage"
TEST_WORKSPACE_ID = "workspace-id"


def make_service(repository, probe, storage_root=TEST_STORAGE_ROOT, workspace_id=TEST_WORKSPACE_ID):
    return MediaImportService(repository, probe, storage_root, workspace_id)


class RecordingRepository(MediaAssetRepository):
    def __init__(self, duplicate=None, error=None, write_error=None):
        self.calls = []
        self.duplicate = duplicate
        self.error = error
        self.write_calls = []
        self.write_error = write_error

    def get_by_content_hash(self, workspace_id, digest):
        self.calls.append((workspace_id, digest))
        if self.error:
            raise self.error
        return self.duplicate

    def create_asset(self, item):
        self.write_calls.append(item)
        if self.write_error:
            raise self.write_error
        return item


_DEFAULT_PROBE_RESULT = object()


class RecordingProbe:
    def __init__(self, result=_DEFAULT_PROBE_RESULT, error=None):
        self.calls = []
        self.result = result if result is not _DEFAULT_PROBE_RESULT else MediaProbeResult(MediaMetadata(), "test", (), False)
        self.error = error

    def probe(self, source):
        self.calls.append(source)
        if self.error:
            raise self.error
        return self.result


def asset():
    return MediaAsset(id="asset-id", workspace_id="workspace-id")


def probe_result():
    return MediaProbeResult(MediaMetadata(width=1), "test", ("probe",), False)


def test_result_preserves_asset_probe_and_boolean_identity():
    item = asset()
    probe = probe_result()
    result = MediaImportResult(item, True, probe, ())
    existing = MediaImportResult(item, False, probe, ())
    assert result.asset is item and result.probe_result is probe and result.created is True
    assert existing.created is False


def test_result_materialises_warnings_as_immutable_ordered_tuple():
    source = ["first", "first", "last"]
    result = MediaImportResult(asset(), True, probe_result(), source)
    source.append("later")
    assert result.warnings == ("first", "first", "last")
    assert isinstance(result.warnings, tuple)
    with pytest.raises(FrozenInstanceError):
        result.warnings = ()


def test_result_requires_boolean_created_value():
    with pytest.raises(TypeError, match="created"):
        MediaImportResult(asset(), 1, probe_result(), ())


def test_import_exception_hierarchy_is_independent_of_probe_errors():
    assert issubclass(MediaImportError, Exception)
    assert all(issubclass(error, MediaImportError) for error in (MediaImportValidationError, MediaImportProbeError, MediaImportPersistenceError, MediaImportConstructionError, MediaImportHashError, MediaImportStorageError))
    assert not issubclass(MediaImportError, MediaProbeError)


def test_service_preserves_valid_dependencies_through_read_only_properties():
    repository = RecordingRepository()
    probe = RecordingProbe()
    service = make_service(repository, probe)
    assert service.repository is repository and service.repository is repository
    assert service.metadata_probe is probe and service.metadata_probe is probe
    with pytest.raises(AttributeError):
        service.repository = repository
    with pytest.raises(AttributeError):
        service.metadata_probe = probe


@pytest.mark.parametrize("repository", [None, 1, "repository", object(), RecordingProbe()])
def test_service_rejects_invalid_repository_dependencies(repository):
    with pytest.raises(TypeError, match="repository"):
        MediaImportService(repository, RecordingProbe(), TEST_STORAGE_ROOT, TEST_WORKSPACE_ID)


@pytest.mark.parametrize("probe", [None, 1, "probe", object(), RecordingRepository()])
def test_service_rejects_invalid_probe_dependencies(probe):
    with pytest.raises(TypeError, match="metadata_probe"):
        MediaImportService(RecordingRepository(), probe, TEST_STORAGE_ROOT, TEST_WORKSPACE_ID)


@pytest.mark.parametrize("source", [None, 123, object(), [], {}])
def test_import_file_rejects_non_path_input_without_implicit_string_conversion(source):
    repository = RecordingRepository()
    probe = RecordingProbe()
    service = make_service(repository, probe)
    with pytest.raises(MediaImportValidationError, match="source path"):
        service.import_file(source)
    assert repository.calls == [] and probe.calls == []


@pytest.mark.parametrize("source", ["", "   ", "\t", "\n"])
def test_import_file_rejects_blank_source_paths(source):
    service = make_service(RecordingRepository(), RecordingProbe())
    with pytest.raises(MediaImportValidationError, match="source path"):
        service.import_file(source)


@pytest.mark.parametrize("source", ["missing.mp4", Path("missing.mp4")])
def test_import_file_rejects_missing_file_without_probe_or_repository_calls(tmp_path, source):
    repository = RecordingRepository()
    probe = RecordingProbe()
    service = make_service(repository, probe)
    missing = tmp_path / source
    with pytest.raises(MediaImportValidationError, match="not found"):
        service.import_file(missing)
    assert repository.calls == [] and probe.calls == []


def test_import_file_rejects_directory_without_probe_or_repository_calls(tmp_path):
    repository = RecordingRepository()
    probe = RecordingProbe()
    with pytest.raises(MediaImportValidationError, match="regular file"):
        make_service(repository, probe).import_file(tmp_path)
    assert repository.calls == [] and probe.calls == []


def test_import_file_maps_readability_failure_without_dependency_calls(tmp_path, monkeypatch):
    source = tmp_path / "unreadable.mp4"
    source.write_bytes(b"x")
    repository = RecordingRepository()
    probe = RecordingProbe()
    monkeypatch.setattr("app.media.files.Path.open", lambda *args, **kwargs: (_ for _ in ()).throw(OSError("denied")))
    with pytest.raises(MediaImportValidationError, match="unreadable") as caught:
        make_service(repository, probe).import_file(source)
    assert isinstance(caught.value.__cause__, OSError)
    assert repository.calls == [] and probe.calls == []


@pytest.mark.parametrize("source", ["video.mp4", Path("video.mp4")])
def test_import_file_validates_and_probes_normalized_path_once(tmp_path, source):
    repository = RecordingRepository()
    result = probe_result()
    probe = RecordingProbe(result=result)
    path = tmp_path / source
    path.write_bytes(b"x")
    imported = make_service(repository, probe, tmp_path / "managed").import_file(path)
    assert probe.calls == [path.absolute()] and isinstance(probe.calls[0], Path)
    assert isinstance(imported.asset, MediaAsset) and imported.created is True and imported.probe_result is result
    assert imported.warnings == ("probe",) and imported.duplicate is False and len(repository.calls) == 1 and len(repository.write_calls) == 1


def test_import_file_rejects_unsupported_extension_without_probe_or_repository_calls(tmp_path):
    source = tmp_path / "unsupported.txt"
    source.write_bytes(b"x")
    repository = RecordingRepository()
    probe = RecordingProbe()
    with pytest.raises(MediaImportValidationError, match="Unsupported"):
        make_service(repository, probe).import_file(source)
    assert probe.calls == [] and repository.calls == []


@pytest.mark.parametrize("error", [MediaProbeError("probe failed"), OSError("probe unavailable"), ValueError("bad probe output")])
def test_import_file_translates_probe_failure_and_preserves_cause(tmp_path, error):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"x")
    repository = RecordingRepository()
    probe = RecordingProbe(error=error)
    with pytest.raises(MediaImportProbeError, match="Metadata probing failed") as caught:
        make_service(repository, probe).import_file(source)
    assert caught.value.__cause__ is error and probe.calls == [source.absolute()] and repository.calls == []


@pytest.mark.parametrize("invalid_result", [None, object(), {"metadata": "not a result"}])
def test_import_file_rejects_invalid_probe_result_without_repository_calls(tmp_path, invalid_result):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"x")
    repository = RecordingRepository()
    probe = RecordingProbe(result=invalid_result)
    with pytest.raises(MediaImportProbeError, match="invalid result"):
        make_service(repository, probe).import_file(source)
    assert len(probe.calls) == 1 and repository.calls == []


def test_import_file_accepts_partial_metadata_and_preserves_source_bytes(tmp_path):
    source = tmp_path / "partial.mp4"
    source.write_bytes(b"original")
    result = MediaProbeResult(MediaMetadata(width=1920), "filesystem", ("technical metadata unavailable",), False)
    repository = RecordingRepository()
    imported = make_service(repository, RecordingProbe(result=result), tmp_path / "managed").import_file(source)
    assert imported.asset.duration_seconds is None and imported.asset.audio_codec is None
    assert imported.probe_result is result and imported.warnings == result.warnings and not imported.probe_result.metadata_complete
    assert source.read_bytes() == b"original" and imported.planned_destination.read_bytes() == b"original"
    assert len(repository.calls) == 1 and len(repository.write_calls) == 1


def test_import_file_constructs_unsaved_asset_from_source_and_probe_metadata(tmp_path):
    source = tmp_path / "sample.mp4"
    source.write_bytes(b"12345")
    metadata = MediaMetadata(duration_seconds=3.5, width=1920, height=1080, frame_rate=29.97, video_codec="h264", audio_codec="aac", audio_sample_rate=48000, audio_channels=2, bit_rate=1000, format_name="mov,mp4")
    result = MediaProbeResult(metadata, "test", ("partial",), True)
    repository = RecordingRepository()
    imported = make_service(repository, RecordingProbe(result=result), tmp_path / "managed").import_file(source)
    asset = imported.asset
    assert isinstance(asset, MediaAsset) and asset.source_path == str(source.absolute()) and asset.canonical_path == str(source.absolute())
    assert (asset.filename, asset.extension, asset.media_type, asset.file_size_bytes) == ("sample.mp4", ".mp4", "video", 5)
    assert (asset.duration_seconds, asset.width, asset.height, asset.frame_rate, asset.bit_rate) == (3.5, 1920, 1080, 29.97, 1000)
    assert (asset.video_codec, asset.audio_codec, asset.audio_sample_rate, asset.audio_channels, asset.format_name) == ("h264", "aac", 48000, 2, "mov,mp4")
    assert imported.created is True and imported.probe_result is result and len(repository.calls) == 1 and len(repository.write_calls) == 1


def test_import_file_maps_construction_failure_without_repository_calls(tmp_path, monkeypatch):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"x")
    failure = ValueError("model rejected input")
    monkeypatch.setattr("app.services.media_import.MediaAsset", lambda **kwargs: (_ for _ in ()).throw(failure))
    repository = RecordingRepository()
    with pytest.raises(MediaImportConstructionError, match="construction failed") as caught:
        make_service(repository, RecordingProbe()).import_file(source)
    assert caught.value.__cause__ is failure and repository.calls == []


def test_import_file_hashes_source_bytes_and_queries_repository_once(tmp_path):
    source = tmp_path / "bytes.mp4"
    content = b"same content" * 1000
    source.write_bytes(content)
    repository = RecordingRepository()
    imported = make_service(repository, RecordingProbe(), tmp_path / "managed").import_file(source)
    expected = sha256(content).hexdigest()
    assert imported.asset.content_hash == expected and imported.asset.hash_algorithm == "sha256"
    assert repository.calls == [(TEST_WORKSPACE_ID, expected)] and imported.duplicate is False and imported.created is True and len(repository.write_calls) == 1
    assert source.read_bytes() == content and imported.planned_destination.read_bytes() == content


def test_import_file_detects_duplicate_by_content_not_filename(tmp_path):
    source = tmp_path / "renamed.mp4"
    source.write_bytes(b"identical")
    existing = MediaAsset(id="existing", workspace_id="workspace")
    repository = RecordingRepository(duplicate=existing)
    result = make_service(repository, RecordingProbe(), tmp_path / "managed").import_file(source)
    assert result.asset is existing and result.duplicate is True and result.created is False
    assert existing.id == "existing" and len(repository.calls) == 1 and repository.write_calls == []


def test_import_file_same_name_different_content_is_not_duplicate(tmp_path):
    source = tmp_path / "same.mp4"
    source.write_bytes(b"first")
    first = make_service(RecordingRepository(), RecordingProbe(), tmp_path / "managed").import_file(source).asset.content_hash
    source.write_bytes(b"second")
    repository = RecordingRepository()
    result = make_service(repository, RecordingProbe(), tmp_path / "managed").import_file(source)
    assert result.asset.content_hash != first and result.duplicate is False and result.created is True and len(repository.calls) == 1


def test_import_file_translates_hash_failure_without_repository_lookup(tmp_path, monkeypatch):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"x")
    failure = OSError("hash read failed")
    monkeypatch.setattr("app.services.media_import.hash_file", lambda path: (_ for _ in ()).throw(failure))
    repository = RecordingRepository()
    with pytest.raises(MediaImportHashError, match="hashing failed") as caught:
        make_service(repository, RecordingProbe()).import_file(source)
    assert caught.value.__cause__ is failure and repository.calls == []


def test_import_file_translates_duplicate_lookup_failure(tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"x")
    failure = RuntimeError("database unavailable")
    repository = RecordingRepository(error=failure)
    with pytest.raises(MediaImportPersistenceError, match="duplicate lookup failed") as caught:
        make_service(repository, RecordingProbe()).import_file(source)
    assert caught.value.__cause__ is failure and len(repository.calls) == 1


@pytest.mark.parametrize("root", [None, "storage", 1, object()])
def test_service_rejects_invalid_managed_storage_root(root):
    with pytest.raises(TypeError, match="managed_storage_root"):
        MediaImportService(RecordingRepository(), RecordingProbe(), root, TEST_WORKSPACE_ID)


def test_service_rejects_existing_storage_file_without_creating_anything(tmp_path):
    root = tmp_path / "not-a-directory"
    root.write_bytes(b"x")
    with pytest.raises(MediaImportStorageError, match="directory"):
        MediaImportService(RecordingRepository(), RecordingProbe(), root, TEST_WORKSPACE_ID)
    assert root.read_bytes() == b"x"


def test_service_accepts_missing_storage_root_without_creating_it(tmp_path):
    root = tmp_path / "future-library"
    service = make_service(RecordingRepository(), RecordingProbe(), root)
    assert service.managed_storage_root == root.absolute() and not root.exists()


def test_non_duplicate_import_plans_contained_content_addressed_destination(tmp_path):
    root = tmp_path / "managed"
    source = tmp_path / "original-name.MP4"
    source.write_bytes(b"planned content")
    repository = RecordingRepository()
    result = make_service(repository, RecordingProbe(), root).import_file(source)
    destination = result.planned_destination
    assert destination is not None and destination.is_relative_to(root)
    assert destination.name == f"{result.asset.content_hash}.mp4" and destination.parent.name == result.asset.content_hash[:2]
    assert root.is_dir() and source.read_bytes() == b"planned content" and destination.read_bytes() == b"planned content"
    assert result.asset.source_path == str(source.absolute()) and result.asset.canonical_path == str(source.absolute())
    assert result.created is True and result.duplicate is False and result.probe_result.probe_mode == "test"


def test_storage_plan_is_stable_for_identical_content_and_independent_of_filename(tmp_path):
    root = tmp_path / "managed"
    first = tmp_path / "first.mp4"
    second = tmp_path / "second.mp4"
    first.write_bytes(b"same")
    second.write_bytes(b"same")
    first_result = make_service(RecordingRepository(), RecordingProbe(), root).import_file(first)
    second_result = make_service(RecordingRepository(), RecordingProbe(), root).import_file(second)
    repeat_result = make_service(RecordingRepository(), RecordingProbe(), root).import_file(first)
    assert first_result.planned_destination == repeat_result.planned_destination
    assert first_result.planned_destination.name.startswith(first_result.asset.content_hash)
    assert second_result.planned_destination.name.startswith(second_result.asset.content_hash)
    assert first_result.planned_destination.parent == second_result.planned_destination.parent
    assert first_result.planned_destination == second_result.planned_destination


def test_duplicate_short_circuits_destination_planning_without_mutating_existing_asset(tmp_path):
    root = tmp_path / "managed"
    source = tmp_path / "source.mp4"
    source.write_bytes(b"same")
    existing = MediaAsset(id="existing", workspace_id="workspace", source_path="original")
    result = make_service(RecordingRepository(duplicate=existing), RecordingProbe(), root).import_file(source)
    assert result.asset is existing and result.planned_destination is None and result.duplicate is True and result.created is False
    assert existing.source_path == "original" and not root.exists()


def test_storage_planning_failure_preserves_cause(tmp_path, monkeypatch):
    root = tmp_path / "managed"
    source = tmp_path / "source.mp4"
    source.write_bytes(b"x")
    service = make_service(RecordingRepository(), RecordingProbe(), root)
    failure = ValueError("containment failed")
    monkeypatch.setattr("app.services.media_import.Path.relative_to", lambda *args, **kwargs: (_ for _ in ()).throw(failure))
    with pytest.raises(MediaImportStorageError, match="destination planning failed") as caught:
        service.import_file(source)
    assert caught.value.__cause__ is failure and not root.exists()


def test_managed_copy_is_verified_and_reuses_matching_existing_destination(tmp_path):
    root = tmp_path / "managed"
    source = tmp_path / "source.mp4"
    source.write_bytes(b"verified managed bytes" * 100)
    first = make_service(RecordingRepository(), RecordingProbe(), root).import_file(source)
    destination = first.planned_destination
    before = destination.read_bytes()
    second = make_service(RecordingRepository(), RecordingProbe(), root).import_file(source)
    assert destination.exists() and destination.read_bytes() == source.read_bytes()
    assert second.planned_destination == destination and destination.read_bytes() == before
    assert not list(destination.parent.glob(".media-import-*.tmp"))


def test_conflicting_existing_destination_is_not_overwritten(tmp_path):
    root = tmp_path / "managed"
    source = tmp_path / "source.mp4"
    source.write_bytes(b"expected")
    digest = sha256(b"expected").hexdigest()
    destination = root / "media" / digest[:2] / f"{digest}.mp4"
    destination.parent.mkdir(parents=True)
    destination.write_bytes(b"conflict")
    with pytest.raises(MediaImportStorageError, match="conflicts"):
        make_service(RecordingRepository(), RecordingProbe(), root).import_file(source)
    assert destination.read_bytes() == b"conflict" and source.read_bytes() == b"expected"


def test_copy_failure_cleans_temporary_file_and_preserves_cause(tmp_path, monkeypatch):
    root = tmp_path / "managed"
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    failure = OSError("copy denied")
    monkeypatch.setattr("app.services.media_import.shutil.copyfileobj", lambda *args, **kwargs: (_ for _ in ()).throw(failure))
    with pytest.raises(MediaImportStorageError, match="copy failed") as caught:
        make_service(RecordingRepository(), RecordingProbe(), root).import_file(source)
    assert caught.value.__cause__ is failure
    assert not list(root.rglob(".media-import-*.tmp")) and not list(root.rglob("*.mp4"))


def test_copy_verification_mismatch_removes_temporary_file(tmp_path, monkeypatch):
    root = tmp_path / "managed"
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    service = make_service(RecordingRepository(), RecordingProbe(), root)
    monkeypatch.setattr(service, "_destination_matches", lambda *args: False)
    with pytest.raises(MediaImportStorageError, match="verification failed"):
        service.import_file(source)
    assert not list(root.rglob(".media-import-*.tmp")) and not list(root.rglob("*.mp4"))


def test_successful_import_persists_exactly_once_and_keeps_managed_file(tmp_path):
    root = tmp_path / "managed"
    source = tmp_path / "source.mp4"
    source.write_bytes(b"persisted")
    repository = RecordingRepository()
    result = make_service(repository, RecordingProbe(), root).import_file(source)
    assert result.created is True and result.duplicate is False and repository.write_calls == [result.asset]
    assert result.planned_destination.exists() and result.planned_destination.read_bytes() == b"persisted"
    assert result.asset.workspace_id == TEST_WORKSPACE_ID and source.read_bytes() == b"persisted"


def test_persistence_failure_removes_only_newly_copied_managed_file(tmp_path):
    root = tmp_path / "managed"
    source = tmp_path / "source.mp4"
    source.write_bytes(b"preserve-source")
    failure = RuntimeError("database write failed")
    repository = RecordingRepository(write_error=failure)
    digest = sha256(b"preserve-source").hexdigest()
    destination = root / "media" / digest[:2] / f"{digest}.mp4"
    with pytest.raises(MediaImportPersistenceError, match="persistence failed") as caught:
        make_service(repository, RecordingProbe(), root).import_file(source)
    assert caught.value.__cause__ is failure and repository.write_calls
    assert source.read_bytes() == b"preserve-source" and not destination.exists()


def test_cleanup_failure_does_not_hide_persistence_failure(tmp_path, monkeypatch):
    root = tmp_path / "managed"
    source = tmp_path / "source.mp4"
    source.write_bytes(b"copy")
    failure = RuntimeError("database write failed")
    cleanup_failure = OSError("cleanup denied")
    monkeypatch.setattr("app.services.media_import.Path.unlink", lambda *args, **kwargs: (_ for _ in ()).throw(cleanup_failure))
    with pytest.raises(MediaImportPersistenceError) as caught:
        make_service(RecordingRepository(write_error=failure), RecordingProbe(), root).import_file(source)
    assert caught.value.__cause__ is failure and source.read_bytes() == b"copy"
