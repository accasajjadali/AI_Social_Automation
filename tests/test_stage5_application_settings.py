import json
import os
from pathlib import Path

import pytest

from app.application.settings import (
    ApplicationSettingsController,
    ApplicationSettings,
    LocalApplicationSettingsRepository,
    MAX_RENDER_CONCURRENCY,
    MIN_RENDER_CONCURRENCY,
    SETTINGS_SCHEMA_VERSION,
    SettingsPersistenceError,
    SettingsValidationError,
    validate_settings,
)
from app.domain.editing.exports import OverwritePolicy
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_settings_defaults_are_portable_and_deterministic():
    assert ApplicationSettings() == ApplicationSettings()
    assert ApplicationSettings().default_export_directory == Path("exports")
    assert ApplicationSettings().overwrite_policy is OverwritePolicy.FAIL


def test_settings_validates_profiles_policies_and_concurrency_boundaries(tmp_path):
    assert ApplicationSettings(render_concurrency=MIN_RENDER_CONCURRENCY).render_concurrency == MIN_RENDER_CONCURRENCY
    assert ApplicationSettings(render_concurrency=MAX_RENDER_CONCURRENCY).render_concurrency == MAX_RENDER_CONCURRENCY
    with pytest.raises(SettingsValidationError, match="overwrite"):
        ApplicationSettings(overwrite_policy="replace")
    with pytest.raises(SettingsValidationError, match="profile"):
        ApplicationSettings(default_export_profile="unknown")
    for invalid in (0, MAX_RENDER_CONCURRENCY + 1, True, 1.0):
        with pytest.raises(SettingsValidationError):
            ApplicationSettings(render_concurrency=invalid)
    assert ApplicationSettings(default_export_directory=tmp_path / "path with spaces").default_export_directory.name == "path with spaces"


def test_settings_reject_blank_paths_and_unsupported_schema():
    with pytest.raises(SettingsValidationError, match="Settings file"):
        LocalApplicationSettingsRepository("  ")
    with pytest.raises(SettingsValidationError, match="Default export directory"):
        ApplicationSettings(default_export_directory="\t")
    with pytest.raises(SettingsValidationError, match="schema"):
        ApplicationSettings(schema_version=SETTINGS_SCHEMA_VERSION + 1)


def test_settings_validation_uses_injected_executable_probe_only(tmp_path):
    settings = ApplicationSettings(ffmpeg_executable=tmp_path / "ffmpeg.exe")
    assert validate_settings(settings, lambda candidate: candidate == settings.ffmpeg_executable) is settings
    with pytest.raises(SettingsValidationError, match="FFmpeg executable"):
        validate_settings(settings, lambda _candidate: False)


def test_repository_defaults_when_settings_file_is_missing(tmp_path):
    repository = LocalApplicationSettingsRepository(tmp_path / "local" / "settings.json")
    assert repository.load() == ApplicationSettings()
    assert not repository.path.exists()


def test_repository_round_trip_is_exact_and_deterministic(tmp_path):
    repository = LocalApplicationSettingsRepository(tmp_path / "settings.json")
    settings = ApplicationSettings(
        ffmpeg_executable=Path("tools/ffmpeg.exe"),
        ffprobe_executable=Path("tools/ffprobe.exe"),
        default_export_directory=Path("exports with spaces"),
        temporary_directory=Path("working"),
        overwrite_policy=OverwritePolicy.OVERWRITE,
        default_export_profile="tiktok",
        render_concurrency=3,
    )
    assert repository.save(settings) == settings
    assert repository.load() == settings
    payload = json.loads(repository.path.read_text(encoding="utf-8"))
    assert list(payload) == sorted(payload)
    assert "pickle" not in repository.path.read_text(encoding="utf-8")


def test_repository_rejects_malformed_or_incompatible_data_without_overwriting(tmp_path):
    repository = LocalApplicationSettingsRepository(tmp_path / "settings.json")
    repository.path.write_text("{not json", encoding="utf-8")
    with pytest.raises(SettingsPersistenceError, match="Could not load"):
        repository.load()
    assert repository.path.read_text(encoding="utf-8") == "{not json"
    repository.path.write_text(json.dumps({"schema_version": 999}), encoding="utf-8")
    with pytest.raises(SettingsPersistenceError, match="unsupported or missing"):
        repository.load()


def test_atomic_save_failure_keeps_prior_file_and_removes_temporary_file(tmp_path, monkeypatch):
    repository = LocalApplicationSettingsRepository(tmp_path / "settings.json")
    original = ApplicationSettings(default_export_profile="youtube_shorts")
    repository.save(original)
    prior = repository.path.read_text(encoding="utf-8")

    def fail_replace(_source, _target):
        raise OSError("replacement failed")

    monkeypatch.setattr("app.application.settings.os.replace", fail_replace)
    with pytest.raises(SettingsPersistenceError, match="Could not save"):
        repository.save(ApplicationSettings(default_export_profile="tiktok"))
    assert repository.path.read_text(encoding="utf-8") == prior
    assert list(tmp_path.glob("*.tmp")) == []


def test_settings_are_immutable():
    settings = ApplicationSettings()
    with pytest.raises(Exception):
        settings.render_concurrency = 2


def test_controller_persists_then_propagates_once_and_keeps_active_value_on_validation_failure(tmp_path):
    repository = LocalApplicationSettingsRepository(tmp_path / "settings.json")
    calls = []
    controller = ApplicationSettingsController(repository, propagators=(calls.append,))
    assert controller.load().settings == ApplicationSettings()
    candidate = ApplicationSettings(default_export_profile="tiktok")
    result = controller.save(candidate)
    assert result.settings == candidate
    assert result.message == "Settings saved."
    assert calls == [candidate]
    assert repository.load() == candidate
    failed = controller.save(ApplicationSettings(ffmpeg_executable="ffmpeg.exe")) if False else controller.save(object())
    assert failed.settings == candidate
    assert calls == [candidate]


def test_controller_rolls_back_durable_value_when_post_save_propagation_fails(tmp_path):
    repository = LocalApplicationSettingsRepository(tmp_path / "settings.json")
    controller = ApplicationSettingsController(repository)
    original = ApplicationSettings(default_export_profile="youtube_shorts")
    assert controller.save(original).settings == original
    controller.propagators = (lambda _settings: (_ for _ in ()).throw(RuntimeError("propagation failed")),)
    failed = controller.save(ApplicationSettings(default_export_profile="tiktok"))
    assert "Could not save settings" in failed.message
    assert controller.settings == original
    assert repository.load() == original


def test_controller_converts_raw_presentation_values_only_at_its_boundary(tmp_path):
    controller = ApplicationSettingsController(LocalApplicationSettingsRepository(tmp_path / "settings.json"))
    controller.load()
    saved = controller.save_values(default_export_profile="tiktok", render_concurrency=2)
    assert saved.settings.default_export_profile == "tiktok"
    failed = controller.save_values(default_export_profile="not-a-profile")
    assert "Could not save settings" in failed.message
    assert controller.settings.default_export_profile == "tiktok"


def test_controller_has_immutable_draft_edit_cancel_and_reset_flow(tmp_path):
    controller = ApplicationSettingsController(LocalApplicationSettingsRepository(tmp_path / "settings.json"))
    initial = controller.load()
    assert initial.draft == initial.settings and not initial.has_unsaved_changes
    edited = controller.edit(default_export_profile="tiktok")
    assert edited.draft.default_export_profile == "tiktok" and edited.has_unsaved_changes and edited.can_save
    assert controller.cancel().draft == initial.settings
    reset = controller.reset()
    assert reset.draft == ApplicationSettings() and not reset.has_unsaved_changes


@pytest.mark.parametrize("field", ["ffmpeg_executable", "ffprobe_executable", "default_export_directory", "temporary_directory"])
def test_controller_chooser_is_injected_invoked_once_and_never_persists_before_save(tmp_path, field):
    repository = LocalApplicationSettingsRepository(tmp_path / "settings.json")
    controller = ApplicationSettingsController(repository); controller.load(); calls = []
    chosen = tmp_path / "path with spaces" / field
    state = controller.choose(field, lambda: calls.append(field) or chosen)
    assert calls == [field] and getattr(state.draft, field) == chosen
    assert not repository.path.exists() and state.has_unsaved_changes
    assert controller.choose(field, lambda: None).draft == state.draft


def test_chooser_invalid_value_and_cancel_preserve_previous_draft(tmp_path):
    controller = ApplicationSettingsController(LocalApplicationSettingsRepository(tmp_path / "settings.json")); controller.load()
    prior = controller.edit(default_export_profile="tiktok")
    failed = controller.choose("ffmpeg_executable", lambda: object())
    assert failed.draft == prior.draft and "Could not update" in failed.message
    assert controller.choose("not-supported", lambda: "x").draft == prior.draft


def test_save_draft_persists_once_propagates_once_and_publishes_once(tmp_path):
    repository = LocalApplicationSettingsRepository(tmp_path / "settings.json")
    propagated, published = [], []
    controller = ApplicationSettingsController(repository, propagators=(propagated.append,), observers=(published.append,))
    controller.load(); controller.edit(default_export_profile="tiktok")
    saved = controller.save_draft()
    assert saved.settings.default_export_profile == "tiktok" and not saved.has_unsaved_changes
    assert propagated == [saved.settings] and published == [saved] and repository.load() == saved.settings


def test_settings_page_binds_only_injected_controller_and_chooser_providers(tmp_path):
    from PySide6.QtWidgets import QApplication
    from app.gui.settings import SettingsPage
    application = QApplication.instance() or QApplication([])
    repository = LocalApplicationSettingsRepository(tmp_path / "settings.json")
    controller = ApplicationSettingsController(repository)
    calls = []
    page = SettingsPage(controller, {"default_export_directory": lambda: calls.append("export") or tmp_path / "exports with spaces"})
    page.chooser_buttons["default_export_directory"].click()
    assert calls == ["export"] and controller.settings == ApplicationSettings() and controller._draft.default_export_directory.name == "exports with spaces"
    assert page.save_button.isEnabled()
    page.save_button.click()
    assert repository.load().default_export_directory.name == "exports with spaces" and page.message.text() == "Settings saved."
    page.close(); application.processEvents()
