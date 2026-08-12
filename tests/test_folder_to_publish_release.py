import json
import socket

from app.application.offline_acceptance import OfflineAcceptanceRunner


def test_offline_acceptance_is_isolated_idempotent_and_source_safe(tmp_path, monkeypatch):
    def network_forbidden(*_args, **_kwargs):
        raise AssertionError("The offline acceptance fixture attempted network access.")

    monkeypatch.setattr(socket, "socket", network_forbidden)
    report = OfflineAcceptanceRunner().run(tmp_path)

    assert report.passed
    assert report.network_requests == 0
    assert report.mapping_isolation_verified
    assert report.source_files_unchanged
    assert report.duplicate_attempts_blocked == 2


def test_offline_acceptance_reconstructs_and_remains_deterministic(tmp_path):
    first = OfflineAcceptanceRunner().run(tmp_path)
    second = OfflineAcceptanceRunner().run(tmp_path)

    assert first == second
    journal = json.loads((tmp_path / "dispatch" / "journal.json").read_text(encoding="utf-8"))
    assert len(journal) == 4
    assert {item["identity"]["mapping_id"] for item in journal} == {"mapping-a", "mapping-b"}


def test_release_manifest_is_secret_free_and_truthful():
    manifest = json.loads(
        open("docs/folder-to-publish-release-manifest.json", encoding="utf-8").read()
    )
    serialized = json.dumps(manifest).casefold()

    assert manifest["release_status"] == "offline-ready"
    assert manifest["live_publishing_status"] == "blocked_pending_external_approvals"
    assert manifest["desktop_must_be_running_for_local_schedule"] is True
    assert all(value == "pending" for value in manifest["external_gates"].values())
    for marker in ("access_token", "refresh_token", "client_secret", "private_key"):
        assert marker not in serialized
