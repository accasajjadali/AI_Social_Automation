"""Desktop application entry point."""
import sys
from PySide6.QtWidgets import QApplication
from app.gui.main_window import MainWindow
def create_application(argv: list[str] | None = None) -> QApplication: return QApplication.instance() or QApplication(argv or sys.argv)
def run() -> int:
    application=create_application(); window=MainWindow(); window.show(); return application.exec()
