"""Desktop application entry point."""
import sys
from PySide6.QtWidgets import QApplication
from app.gui.main_window import MainWindow
from app.runtime import validate_python_runtime
from app.application.desktop_bootstrap import DesktopStartupError, build_desktop_runtime
def create_application(argv: list[str] | None = None) -> QApplication: return QApplication.instance() or QApplication(argv or sys.argv)
def run(*, workspace_id: str | None = None) -> int:
    try:
        validate_python_runtime()
        runtime = build_desktop_runtime(workspace_id=workspace_id)
    except Exception as error:
        raise SystemExit(f"Application cannot start: {error}") from None
    application=create_application(); window=MainWindow(container=runtime.application); window.show(); return application.exec()


def main() -> int:
    """Launch the desktop application from the module entry point."""
    return run()


if __name__ == "__main__":
    raise SystemExit(main())
