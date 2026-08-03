import pytest

from app.runtime import RuntimeCompatibilityError, validate_python_runtime


def test_documented_python_range_accepts_supported_versions():
    for version in ((3, 11, 0), (3, 12, 0), (3, 13, 0), (3, 14, 0)):
        validate_python_runtime(version)


@pytest.mark.parametrize("version", ((3, 10, 9), (3, 15, 0)))
def test_unsupported_python_runtime_has_safe_actionable_message(version):
    with pytest.raises(RuntimeCompatibilityError, match="CPython 3.11 through 3.14"):
        validate_python_runtime(version)


def test_desktop_startup_exits_safely_before_creating_qt_on_runtime_failure(monkeypatch):
    from app.gui import application

    monkeypatch.setattr(
        application,
        "validate_python_runtime",
        lambda: (_ for _ in ()).throw(RuntimeCompatibilityError("unsupported")),
    )
    with pytest.raises(SystemExit, match="Application cannot start: unsupported"):
        application.run()
