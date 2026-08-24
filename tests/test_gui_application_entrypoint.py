import app.gui.application as application


def test_application_main_delegates_to_desktop_runner(monkeypatch):
    monkeypatch.setattr(application, "run", lambda: 17)
    assert application.main() == 17


def test_application_module_has_executable_guard():
    source = open(application.__file__, encoding="utf-8").read()
    assert 'if __name__ == "__main__":' in source
    assert "raise SystemExit(main())" in source
