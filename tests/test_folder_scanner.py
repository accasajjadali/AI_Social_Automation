from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.application.folder_routing import FolderAccountMapping, SourceFolder
from app.application.folder_scanner import FolderScanService
from app.domain.publishing import PublishingPlatform
from tests.test_folder_to_publish_persistence import _repository


def _scanner(tmp_path):
    repo, _sessions, _db = _repository(tmp_path)
    source = tmp_path / "source"; source.mkdir()
    repo.create_folder(SourceFolder("folder", "workspace-a", str(source), "Source"))
    repo.create_mapping(FolderAccountMapping("map-a", "workspace-a", "folder", "account-a", PublishingPlatform.YOUTUBE, "channel-a", "profile-a"))
    repo.create_mapping(FolderAccountMapping("map-b", "workspace-a", "folder", "account-b", PublishingPlatform.YOUTUBE, "channel-b", "profile-a"))
    return repo, source, FolderScanService(repo, (".mp4", ".mov"))


def test_scan_is_deterministic_idempotent_and_mapping_scoped(tmp_path):
    repo, source, scanner = _scanner(tmp_path)
    (source / "b.mp4").write_bytes(b"video-b"); (source / "a.mp4").write_bytes(b"video-a")
    (source / "note.txt").write_text("ignored"); (source / "partial.mp4.part").write_bytes(b"ignored"); (source / ".hidden.mp4").write_bytes(b"ignored")
    first = scanner.scan_mapping("workspace-a", "map-a")
    assert first.discovered == 2 and first.existing == 0
    assert {Path(item.source_path).name for item in repo.list_source_files("workspace-a", "map-a")} == {"a.mp4", "b.mp4"}
    assert scanner.scan_mapping("workspace-a", "map-a").existing == 2
    assert scanner.scan_mapping("workspace-a", "map-b").discovered == 2
    assert {item.mapping_id for item in repo.list_source_files("workspace-a", "map-a")} == {"map-a"}
    assert any("unsupported" in value for value in first.skipped)
    assert any("hidden" in value for value in first.skipped)


def test_scan_respects_pause_and_preserves_sources(tmp_path):
    repo, source, scanner = _scanner(tmp_path)
    original = b"original"; path = source / "one.mp4"; path.write_bytes(original)
    repo.set_mapping_enabled("workspace-a", "map-a", False)
    result = scanner.scan_mapping("workspace-a", "map-a")
    assert result.error == "Mapping is paused or unavailable."
    assert path.read_bytes() == original
    repo.retire_mapping("workspace-a", "map-b")
    assert scanner.scan_enabled("workspace-a") == ()

def test_probe_evidence_is_mapping_scoped_and_failure_is_sanitized(tmp_path):
    repo, source, _unused_scanner = _scanner(tmp_path); path=source / "one.mp4"; path.write_bytes(b"video")
    from app.media.probes import MediaMetadata, MediaProbeResult
    class Probe:
        def probe(self, _path): return MediaProbeResult(MediaMetadata(width=1920,height=1080,video_codec="h264",duration_seconds=1,frame_rate=30), "fake", (), True)
    scanner=FolderScanService(repo,(".mp4",),Probe()); assert scanner.scan_mapping("workspace-a","map-a").discovered == 1
    with repo.sessions() as session:
        row=session.query(__import__("app.database.models",fromlist=["FolderSourceFileRecord"]).FolderSourceFileRecord).filter_by(mapping_id="map-a").one()
        assert row.eligibility == "eligible" and '"width":1920' in row.probe_json


def test_new_mapping_skips_content_seen_before_its_activation(tmp_path):
    repo, source, scanner = _scanner(tmp_path)
    existing = source / "existing.mp4"
    existing.write_bytes(b"existing video")
    assert scanner.scan_mapping("workspace-a", "map-a").discovered == 1

    activated_at = (datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat()
    repo.update_mapping_configuration(
        "workspace-a",
        "map-b",
        {"source_tracking": {"mode": "new_only", "activated_at": activated_at}},
    )

    baseline = scanner.scan_mapping("workspace-a", "map-b")
    assert baseline.discovered == 0
    assert baseline.existing == 1

    fresh = source / "fresh.mp4"
    fresh.write_bytes(b"fresh video")
    later = scanner.scan_mapping("workspace-a", "map-b")
    assert later.discovered == 1
    assert {Path(item.source_path).name for item in repo.list_source_files("workspace-a", "map-b")} == {"fresh.mp4"}
