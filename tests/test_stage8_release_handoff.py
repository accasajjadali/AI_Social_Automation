"""Deterministic release-handoff truthfulness checks; no external release actions."""
from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_release_manifest_states_only_the_verified_internal_release_boundary():
    text = (ROOT / "docs" / "release-manifest.md").read_text(encoding="utf-8").casefold()
    assert "unsigned internal windows desktop release candidate" in text
    assert "remote publishing is disabled" in text
    assert "interactive executable launch/restart: verified locally" in text
    assert "external release gates" in text
    assert "facebook, instagram, and tiktok remain disabled" in text
    assert "release owner: sajjad ali" in text and "support owner: sajjad ali" in text
    assert "archive sha-256" in text and "clean-machine-acceptance.md" in text


def test_release_configuration_excludes_user_data_secrets_and_test_sources():
    spec = (ROOT / "packaging" / "ai_media_studio.spec").read_text(encoding="utf-8").casefold()
    build = (ROOT / "scripts" / "build_windows.ps1").read_text(encoding="utf-8").casefold()
    assert "excludes=[\"tests\", \"pytest\", \"__pycache__\"]" in spec
    assert "credential" not in spec + build
    assert "--clean" in build and "param([switch]$release)" in build
