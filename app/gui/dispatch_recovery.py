"""Operator-facing recovery view for recorded remote dispatch attempts."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class DispatchRecoveryPage(QWidget):
    """Read-only status plus explicit safe-retry guidance.

    The screen never invokes a platform transport. It exposes persisted facts so
    an operator can decide whether a separately governed attempt is safe.
    """

    def __init__(self, service) -> None:
        super().__init__()
        self._service = service
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Dispatch Status and Recovery"))
        self.notice = QLabel(
            "Ambiguous attempts require checking the exact destination account. "
            "They are never retried automatically."
        )
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            (
                "Platform",
                "Destination",
                "Mapping",
                "Status",
                "Attempt",
                "Remote item",
                "Recovery",
            )
        )
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(self.refresh)
        layout.addWidget(self.notice)
        layout.addWidget(self.table)
        layout.addWidget(self.refresh_button)
        self.refresh()

    def refresh(self) -> None:
        try:
            records = self._service.records()
        except Exception:
            self.table.setRowCount(0)
            self.notice.setText("Dispatch history is unavailable. No retry was started.")
            return
        self.table.setRowCount(len(records))
        for row, record in enumerate(records):
            decision = self._service.retry_decision(record.id)
            latest = record.latest
            remote = latest.remote_id or latest.remote_url or "Not confirmed"
            values = (
                record.identity.platform.value,
                record.identity.destination_identity,
                record.identity.mapping_id,
                record.state.value,
                record.identity.remote_attempt_identity,
                remote,
                decision.message,
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(256, record.id)
                self.table.setItem(row, column, item)
