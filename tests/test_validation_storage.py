from pathlib import Path
import pytest
from app.cli import _check_directory


def test_validation_creates_missing_application_directory(tmp_path: Path):
    target = tmp_path / "content" / "workspaces"
    message = _check_directory(target, "Workspace storage root")
    assert target.is_dir()
    assert message.startswith("[PASS]")
    assert not list(target.glob(".validation-*.tmp"))


def test_validation_reports_file_instead_of_directory(tmp_path: Path):
    target = tmp_path / "not-a-directory"
    target.write_text("file", encoding="utf-8")
    with pytest.raises((FileExistsError, ValueError)):
        _check_directory(target, "Content root")
