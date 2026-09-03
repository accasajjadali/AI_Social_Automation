"""Transactional persistence for explicit Folder-to-Publish routing records."""
from __future__ import annotations

from datetime import datetime, timezone
import json

from sqlalchemy import func, select

from app.application.folder_routing import (
    AutomationRunState,
    DerivedFolderOutput,
    FolderAccountMapping,
    FolderAutomationRun,
    FolderRoutingError,
    MappingFileState,
    MappingSourceFile,
    SourceFolder,
    decode_configuration,
    transition_allowed,
)
from app.database.models import (
    ChannelProfileRecord,
    FolderAccountMappingRecord,
    FolderAutomationRunRecord,
    FolderDerivedOutputRecord,
    FolderSourceFileRecord,
    FolderSourceRecord,
    SocialAccount,
)


class FolderRoutingRepository:
    """Keeps folder work explicit, workspace-scoped, and account-isolated."""

    def __init__(self, sessions):
        self.sessions = sessions

    @staticmethod
    def _folder(record: FolderSourceRecord) -> SourceFolder:
        return SourceFolder(record.id, record.workspace_id, record.canonical_path, record.label, record.is_active)

    @staticmethod
    def _mapping(record: FolderAccountMappingRecord) -> FolderAccountMapping:
        return FolderAccountMapping(
            record.id, record.workspace_id, record.source_folder_id, record.account_id,
            record.platform, record.destination_identity, record.channel_profile_id,
            decode_configuration(record.configuration_json), record.enabled,
        )

    @staticmethod
    def _file(record: FolderSourceFileRecord) -> MappingSourceFile:
        return MappingSourceFile(
            record.id, record.workspace_id, record.mapping_id, record.source_fingerprint,
            record.source_path, record.state, record.remote_post_id, record.safe_error_code,
        )

    @staticmethod
    def _run(record: FolderAutomationRunRecord) -> FolderAutomationRun:
        return FolderAutomationRun(record.id, record.workspace_id, record.mapping_id, record.state, record.safe_error_code)

    @staticmethod
    def _output(record: FolderDerivedOutputRecord) -> DerivedFolderOutput:
        return DerivedFolderOutput(record.id, record.workspace_id, record.mapping_id, record.source_file_id, record.output_path, record.output_hash, record.state)

    @staticmethod
    def _mapping_record(session, workspace_id: str, mapping_id: str) -> FolderAccountMappingRecord:
        record = session.scalar(select(FolderAccountMappingRecord).where(
            FolderAccountMappingRecord.workspace_id == workspace_id,
            FolderAccountMappingRecord.id == mapping_id,
        ))
        if record is None:
            raise KeyError(mapping_id)
        return record

    def create_folder(self, item: SourceFolder) -> SourceFolder:
        with self.sessions.begin() as session:
            if session.get(FolderSourceRecord, item.id) is not None:
                raise FolderRoutingError("Source folder ID already exists.")
            session.add(FolderSourceRecord(
                id=item.id, workspace_id=item.workspace_id, canonical_path=item.canonical_path,
                label=item.label, is_active=item.is_active,
            ))
        return item

    def get_folder(self, workspace_id: str, folder_id: str) -> SourceFolder | None:
        with self.sessions() as session:
            record = session.scalar(select(FolderSourceRecord).where(
                FolderSourceRecord.workspace_id == workspace_id, FolderSourceRecord.id == folder_id,
            ))
            return None if record is None else self._folder(record)

    def list_folders(self, workspace_id: str) -> tuple[SourceFolder, ...]:
        with self.sessions() as session:
            records = session.scalars(select(FolderSourceRecord).where(
                FolderSourceRecord.workspace_id == workspace_id,
            ).order_by(FolderSourceRecord.canonical_path, FolderSourceRecord.id)).all()
            return tuple(self._folder(record) for record in records)

    def create_mapping(self, item: FolderAccountMapping) -> FolderAccountMapping:
        with self.sessions.begin() as session:
            if session.get(FolderAccountMappingRecord, item.id) is not None:
                raise FolderRoutingError("Folder mapping ID already exists.")
            folder = session.scalar(select(FolderSourceRecord).where(
                FolderSourceRecord.workspace_id == item.workspace_id,
                FolderSourceRecord.id == item.source_folder_id,
            ))
            if folder is None:
                raise FolderRoutingError("Source folder is not in this workspace.")
            account = session.scalar(select(SocialAccount).where(
                SocialAccount.workspace_id == item.workspace_id, SocialAccount.id == item.account_id,
            ))
            if account is None or account.platform != item.platform.value or account.account_identifier != item.destination_identity:
                raise FolderRoutingError("Connected account identity does not match this mapping.")
            if item.channel_profile_id is not None:
                profile = session.scalar(select(ChannelProfileRecord).where(
                    ChannelProfileRecord.workspace_id == item.workspace_id,
                    ChannelProfileRecord.id == item.channel_profile_id,
                ))
                if profile is None:
                    raise FolderRoutingError("Channel profile is not in this workspace.")
            session.add(FolderAccountMappingRecord(
                id=item.id, workspace_id=item.workspace_id, source_folder_id=item.source_folder_id,
                account_id=item.account_id, platform=item.platform.value,
                destination_identity=item.destination_identity, channel_profile_id=item.channel_profile_id,
                configuration_json=item.configuration_json(), enabled=item.enabled,
            ))
        return item

    def restore_mapping(
        self, workspace_id: str, source_folder_id: str, account_id: str, *,
        channel_profile_id: str | None, configuration, enabled: bool = True,
    ) -> FolderAccountMapping | None:
        """Restore one retired folder/account mapping with replacement settings."""
        with self.sessions.begin() as session:
            record = session.scalar(select(FolderAccountMappingRecord).where(
                FolderAccountMappingRecord.workspace_id == workspace_id,
                FolderAccountMappingRecord.source_folder_id == source_folder_id,
                FolderAccountMappingRecord.account_id == account_id,
            ))
            if record is None:
                return None
            if record.retired_at is None:
                raise FolderRoutingError("This folder and account are already mapped.")
            if channel_profile_id is not None:
                profile = session.scalar(select(ChannelProfileRecord).where(
                    ChannelProfileRecord.workspace_id == workspace_id,
                    ChannelProfileRecord.id == channel_profile_id,
                ))
                if profile is None:
                    raise FolderRoutingError("Channel profile is not in this workspace.")
            candidate = FolderAccountMapping(
                record.id, record.workspace_id, record.source_folder_id, record.account_id,
                record.platform, record.destination_identity, channel_profile_id,
                configuration or {}, enabled,
            )
            record.channel_profile_id = channel_profile_id
            record.configuration_json = candidate.configuration_json()
            record.enabled = enabled
            record.retired_at = None
            record.updated_at = datetime.now(timezone.utc)
            session.flush()
            return self._mapping(record)

    def get_mapping(self, workspace_id: str, mapping_id: str) -> FolderAccountMapping | None:
        with self.sessions() as session:
            record = session.scalar(select(FolderAccountMappingRecord).where(
                FolderAccountMappingRecord.workspace_id == workspace_id,
                FolderAccountMappingRecord.id == mapping_id,
            ))
            return None if record is None else self._mapping(record)

    def list_mappings(self, workspace_id: str, *, include_retired: bool = False) -> tuple[FolderAccountMapping, ...]:
        with self.sessions() as session:
            query = select(FolderAccountMappingRecord).where(FolderAccountMappingRecord.workspace_id == workspace_id)
            if not include_retired:
                query = query.where(FolderAccountMappingRecord.retired_at.is_(None))
            records = session.scalars(query.order_by(FolderAccountMappingRecord.source_folder_id, FolderAccountMappingRecord.account_id, FolderAccountMappingRecord.id)).all()
            return tuple(self._mapping(record) for record in records)

    def source_fingerprint_first_seen(
        self, workspace_id: str, source_folder_id: str, source_fingerprint: str
    ):
        """Return when this content was first discovered for any mapping of the folder."""
        with self.sessions() as session:
            return session.scalar(
                select(func.min(FolderSourceFileRecord.created_at))
                .join(
                    FolderAccountMappingRecord,
                    FolderAccountMappingRecord.id == FolderSourceFileRecord.mapping_id,
                )
                .where(
                    FolderSourceFileRecord.workspace_id == workspace_id,
                    FolderAccountMappingRecord.source_folder_id == source_folder_id,
                    FolderSourceFileRecord.source_fingerprint == source_fingerprint,
                )
            )

    def set_mapping_enabled(self, workspace_id: str, mapping_id: str, enabled: bool) -> FolderAccountMapping:
        if not isinstance(enabled, bool):
            raise FolderRoutingError("Mapping enabled state must be boolean.")
        with self.sessions.begin() as session:
            record = self._mapping_record(session, workspace_id, mapping_id)
            if record.retired_at is not None and enabled:
                raise FolderRoutingError("Retired mappings cannot be enabled.")
            record.enabled = enabled
            record.updated_at = datetime.now(timezone.utc)
            session.flush()
            return self._mapping(record)

    def update_mapping_configuration(self, workspace_id: str, mapping_id: str, configuration) -> FolderAccountMapping:
        """Replace one mapping's secret-free configuration without changing its identity."""
        with self.sessions.begin() as session:
            record = self._mapping_record(session, workspace_id, mapping_id)
            candidate = FolderAccountMapping(
                record.id, record.workspace_id, record.source_folder_id, record.account_id,
                record.platform, record.destination_identity, record.channel_profile_id,
                configuration, record.enabled,
            )
            record.configuration_json = candidate.configuration_json()
            record.updated_at = datetime.now(timezone.utc)
            session.flush()
            return self._mapping(record)

    def retire_mapping(self, workspace_id: str, mapping_id: str) -> FolderAccountMapping:
        with self.sessions.begin() as session:
            record = self._mapping_record(session, workspace_id, mapping_id)
            record.enabled = False
            record.retired_at = datetime.now(timezone.utc)
            record.updated_at = record.retired_at
            session.flush()
            return self._mapping(record)

    def get_or_create_source_file(self, item: MappingSourceFile) -> MappingSourceFile:
        with self.sessions.begin() as session:
            mapping = self._mapping_record(session, item.workspace_id, item.mapping_id)
            if not mapping.enabled or mapping.retired_at is not None:
                raise FolderRoutingError("Mapping is paused or retired.")
            existing = session.scalar(select(FolderSourceFileRecord).where(
                FolderSourceFileRecord.mapping_id == item.mapping_id,
                FolderSourceFileRecord.source_fingerprint == item.source_fingerprint,
            ))
            if existing is not None:
                return self._file(existing)
            session.add(FolderSourceFileRecord(
                id=item.id, workspace_id=item.workspace_id, mapping_id=item.mapping_id,
                source_fingerprint=item.source_fingerprint, source_path=item.source_path,
                state=item.state.value, remote_post_id=item.remote_post_id, safe_error_code=item.safe_error_code,
            ))
        return item

    def transition_source_file(self, workspace_id: str, source_file_id: str, next_state: MappingFileState, *, remote_post_id: str | None = None, safe_error_code: str | None = None) -> MappingSourceFile:
        next_state = MappingFileState(next_state)
        with self.sessions.begin() as session:
            record = session.scalar(select(FolderSourceFileRecord).where(
                FolderSourceFileRecord.workspace_id == workspace_id,
                FolderSourceFileRecord.id == source_file_id,
            ))
            if record is None:
                raise KeyError(source_file_id)
            if not transition_allowed(MappingFileState(record.state), next_state):
                raise FolderRoutingError("Invalid mapping source-file state transition.")
            record.state = next_state.value
            record.remote_post_id = remote_post_id
            record.safe_error_code = safe_error_code
            record.updated_at = datetime.now(timezone.utc)
            session.flush()
            return self._file(record)

    def relocate_source_file(
        self, workspace_id: str, source_file_id: str, source_path: str
    ) -> MappingSourceFile:
        """Persist a verified filesystem move without changing source identity."""
        candidate = MappingSourceFile(
            source_file_id, workspace_id, "placeholder", "placeholder", source_path
        ).source_path
        with self.sessions.begin() as session:
            record = session.scalar(select(FolderSourceFileRecord).where(
                FolderSourceFileRecord.workspace_id == workspace_id,
                FolderSourceFileRecord.id == source_file_id,
            ))
            if record is None:
                raise KeyError(source_file_id)
            record.source_path = candidate
            record.updated_at = datetime.now(timezone.utc)
            session.flush()
            return self._file(record)

    def create_run(self, item: FolderAutomationRun) -> FolderAutomationRun:
        with self.sessions.begin() as session:
            mapping = self._mapping_record(session, item.workspace_id, item.mapping_id)
            if not mapping.enabled or mapping.retired_at is not None:
                raise FolderRoutingError("Mapping is paused or retired.")
            if session.get(FolderAutomationRunRecord, item.id) is not None:
                raise FolderRoutingError("Automation run ID already exists.")
            session.add(FolderAutomationRunRecord(
                id=item.id, workspace_id=item.workspace_id, mapping_id=item.mapping_id,
                state=item.state.value, safe_error_code=item.safe_error_code,
            ))
        return item

    def create_output(self, item: DerivedFolderOutput) -> DerivedFolderOutput:
        with self.sessions.begin() as session:
            self._mapping_record(session, item.workspace_id, item.mapping_id)
            source = session.scalar(select(FolderSourceFileRecord).where(
                FolderSourceFileRecord.workspace_id == item.workspace_id,
                FolderSourceFileRecord.id == item.source_file_id,
            ))
            if source is None or source.mapping_id != item.mapping_id:
                raise FolderRoutingError("Derived output source does not belong to this mapping.")
            session.add(FolderDerivedOutputRecord(
                id=item.id, workspace_id=item.workspace_id, mapping_id=item.mapping_id,
                source_file_id=item.source_file_id, output_path=item.output_path,
                output_hash=item.output_hash, state=item.state,
            ))
        return item

    def list_runs(self, workspace_id: str, mapping_id: str) -> tuple[FolderAutomationRun, ...]:
        with self.sessions() as session:
            records = session.scalars(select(FolderAutomationRunRecord).where(
                FolderAutomationRunRecord.workspace_id == workspace_id,
                FolderAutomationRunRecord.mapping_id == mapping_id,
            ).order_by(FolderAutomationRunRecord.created_at, FolderAutomationRunRecord.id)).all()
            return tuple(self._run(record) for record in records)

    def list_outputs(self, workspace_id: str, mapping_id: str) -> tuple[DerivedFolderOutput, ...]:
        with self.sessions() as session:
            records = session.scalars(select(FolderDerivedOutputRecord).where(
                FolderDerivedOutputRecord.workspace_id == workspace_id,
                FolderDerivedOutputRecord.mapping_id == mapping_id,
            ).order_by(FolderDerivedOutputRecord.created_at, FolderDerivedOutputRecord.id)).all()
            return tuple(self._output(record) for record in records)

    def list_source_files(self, workspace_id: str, mapping_id: str) -> tuple[MappingSourceFile, ...]:
        with self.sessions() as session:
            records = session.scalars(select(FolderSourceFileRecord).where(
                FolderSourceFileRecord.workspace_id == workspace_id,
                FolderSourceFileRecord.mapping_id == mapping_id,
            ).order_by(FolderSourceFileRecord.created_at, FolderSourceFileRecord.id)).all()
            return tuple(self._file(record) for record in records)

    def record_probe(self, workspace_id: str, source_file_id: str, metadata: dict[str, object], eligibility: str, safe_error_code: str | None = None) -> None:
        with self.sessions.begin() as session:
            record = session.scalar(select(FolderSourceFileRecord).where(FolderSourceFileRecord.workspace_id == workspace_id, FolderSourceFileRecord.id == source_file_id))
            if record is None: raise KeyError(source_file_id)
            record.probe_json = json.dumps(metadata, sort_keys=True, separators=(",", ":"))
            record.eligibility, record.safe_error_code, record.updated_at = eligibility, safe_error_code, datetime.now(timezone.utc)
