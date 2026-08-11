"""Status-only desktop page for configured AI provider identities."""

from PySide6.QtWidgets import QHeaderView, QLabel, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

from app.application.ai_providers import AiProvidersController


class AiProvidersPage(QWidget):
    def __init__(self, controller: AiProvidersController) -> None:
        super().__init__()
        self.controller = controller
        layout = QVBoxLayout(self)
        title = QLabel("AI Providers")
        title.setStyleSheet("font-size: 24px; font-weight: 600;")
        layout.addWidget(title)
        self.message = QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(("Provider", "Status", "Capabilities", "Configured", "Enabled", "Default", "Connection State"))
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table)
        self.refresh_button = QPushButton("Refresh provider status")
        self.refresh_button.clicked.connect(self.refresh)
        layout.addWidget(self.refresh_button)
        layout.addStretch()
        self.refresh()

    def refresh(self) -> None:
        state = self.controller.refresh()
        self.message.setText(state.message)
        self.table.setRowCount(len(state.rows))
        for row_index, row in enumerate(state.rows):
            for column, value in enumerate((row.provider, row.status, row.capabilities, row.configured, row.enabled, row.default, row.connection_state)):
                self.table.setItem(row_index, column, QTableWidgetItem(value))
