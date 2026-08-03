"""Offline release-configuration and frozen-path validation."""
from pathlib import Path
import pytest
from app.runtime_paths import RuntimePathError, application_root, resource_path, user_paths
from app.version import APPLICATION_NAME, APPLICATION_SLUG, APPLICATION_VERSION, SUPPORTED_WINDOWS_ARCHITECTURES

def test_release_metadata_and_build_configuration_are_deterministic_and_secret_free():
    spec=Path("packaging/ai_media_studio.spec").read_text(encoding="utf-8").casefold(); script=Path("scripts/build_windows.ps1").read_text(encoding="utf-8").casefold()
    assert APPLICATION_NAME == "AI Media Studio" and APPLICATION_SLUG == "ai-media-studio" and APPLICATION_VERSION == "0.2.0" and SUPPORTED_WINDOWS_ARCHITECTURES == ("x86_64",)
    assert "console=false" in spec and "desktop_entry.py" in spec and "tests" in spec and "--clean" in script and "--specpath" not in script
    assert not any(value in spec+script for value in ("access_token","client_secret","refresh_token","credential"))

def test_source_and_frozen_resource_paths_are_safe_for_spaces_unicode_and_missing_resources(tmp_path):
    root=application_root(); assert (root/"app").is_dir()
    frozen=tmp_path/"space ü"; frozen.mkdir(); executable=frozen/"ai-media-studio.exe"; executable.write_bytes(b"")
    assert application_root(executable=executable,frozen=True)==frozen
    with pytest.raises(RuntimePathError): resource_path("../secret",executable=executable,frozen=True)
    with pytest.raises(RuntimePathError): resource_path("missing.txt",executable=executable,frozen=True)


def test_frozen_resource_path_uses_the_pyinstaller_bundle_not_the_install_directory(tmp_path):
    executable = tmp_path / "install" / "ai-media-studio.exe"; executable.parent.mkdir(parents=True); executable.write_bytes(b"")
    bundle = tmp_path / "install" / "_internal"; config = bundle / "app" / "config" / "default.yaml"; config.parent.mkdir(parents=True); config.write_text("safe", encoding="utf-8")
    assert resource_path("app/config/default.yaml", executable=executable, frozen=True, bundle_root=bundle) == config

def test_user_data_paths_are_writable_per_user_not_install_root(tmp_path):
    paths=user_paths(local_app_data=tmp_path/"Local App Data ü")
    assert paths["root"].parent==tmp_path/"Local App Data ü" and paths["database"].parent.name=="data"
    paths["logs"].mkdir(parents=True); (paths["logs"] / "test.log").write_text("safe",encoding="utf-8")

def test_release_documentation_is_truthful_about_no_installer_signing_or_automatic_updates():
    text=Path("docs/windows-release.md").read_text(encoding="utf-8").casefold()
    checklist=Path("docs/release-acceptance.md").read_text(encoding="utf-8").casefold()
    assert "not an installer" in text and "automatic updates are not" in text and "no signing key" in text and "%localappdata%" in text and "clean-machine" in checklist
