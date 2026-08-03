"""Explicit, non-destructive legacy credential migration planning."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LegacyCredentialMigrationPlan:
    account_id: str
    legacy_record_exists: bool
    action: str
    message: str


class LegacyCredentialMigrationService:
    """Plans recovery without reading, exporting, deleting, or decrypting legacy data."""
    def __init__(self, legacy_repository):
        self.legacy_repository = legacy_repository

    def plan(self, account_id: str) -> LegacyCredentialMigrationPlan:
        exists = self.legacy_repository.get(account_id) is not None
        if exists:
            return LegacyCredentialMigrationPlan(account_id, True, "reconnect_required", "Reconnect after an approved secure store is configured. Legacy credentials were not changed.")
        return LegacyCredentialMigrationPlan(account_id, False, "none", "No legacy credential record is present.")
