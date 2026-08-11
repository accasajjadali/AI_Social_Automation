"""Secret-free, mapping-isolated persistence for deterministic clip proposals."""
from __future__ import annotations

import json
from sqlalchemy import select

from app.application.moment_analysis import ClipProposal
from app.database.models import ClipProposalRecord, FolderSourceFileRecord, TranscriptRecord


class ClipProposalRepository:
    def __init__(self, sessions):
        self.sessions = sessions

    @staticmethod
    def _decode(row: ClipProposalRecord) -> ClipProposal:
        try:
            return ClipProposal(row.id, row.start_seconds, row.end_seconds, row.score,
                tuple(tuple(item) for item in json.loads(row.score_components_json)), tuple(json.loads(row.reasons_json)),
                row.transcript_excerpt, row.hook_candidate, tuple(json.loads(row.warnings_json)), row.rank)
        except (TypeError, ValueError, json.JSONDecodeError) as error:
            raise ValueError("Stored clip proposal is invalid.") from error

    def save(self, workspace_id: str, mapping_id: str, source_file_id: str, run_id: str | None,
             transcript_id: str, source_fingerprint: str, policy_version: str,
             proposals: tuple[ClipProposal, ...]) -> tuple[ClipProposal, ...]:
        with self.sessions.begin() as session:
            source = session.scalar(select(FolderSourceFileRecord).where(
                FolderSourceFileRecord.workspace_id == workspace_id, FolderSourceFileRecord.mapping_id == mapping_id,
                FolderSourceFileRecord.id == source_file_id))
            transcript = session.scalar(select(TranscriptRecord).where(
                TranscriptRecord.workspace_id == workspace_id, TranscriptRecord.mapping_id == mapping_id,
                TranscriptRecord.source_file_id == source_file_id, TranscriptRecord.id == transcript_id))
            if source is None or transcript is None or transcript.source_fingerprint != source_fingerprint:
                raise ValueError("Proposal evidence is unavailable.")
            existing = session.scalars(select(ClipProposalRecord).where(
                ClipProposalRecord.workspace_id == workspace_id, ClipProposalRecord.mapping_id == mapping_id,
                ClipProposalRecord.source_file_id == source_file_id, ClipProposalRecord.transcript_id == transcript_id,
                ClipProposalRecord.source_fingerprint == source_fingerprint, ClipProposalRecord.policy_version == policy_version,
                ClipProposalRecord.state == "active").order_by(ClipProposalRecord.rank)).all()
            if existing:
                return tuple(self._decode(row) for row in existing)
            for stale in session.scalars(select(ClipProposalRecord).where(
                ClipProposalRecord.workspace_id == workspace_id, ClipProposalRecord.mapping_id == mapping_id,
                ClipProposalRecord.source_file_id == source_file_id, ClipProposalRecord.state == "active")).all():
                stale.state = "superseded"
            for proposal in proposals:
                session.add(ClipProposalRecord(id=proposal.id, workspace_id=workspace_id, mapping_id=mapping_id,
                    source_file_id=source_file_id, run_id=run_id, transcript_id=transcript_id,
                    source_fingerprint=source_fingerprint, policy_version=policy_version, state="active",
                    start_seconds=proposal.start_seconds, end_seconds=proposal.end_seconds, score=proposal.score,
                    score_components_json=json.dumps(proposal.score_components, separators=(",", ":")),
                    reasons_json=json.dumps(proposal.reasons, separators=(",", ":")), transcript_excerpt=proposal.transcript_excerpt,
                    hook_candidate=proposal.hook_candidate, warnings_json=json.dumps(proposal.warnings, separators=(",", ":")), rank=proposal.rank))
            return proposals

    def list_active(self, workspace_id: str, mapping_id: str, source_file_id: str) -> tuple[ClipProposal, ...]:
        with self.sessions() as session:
            rows = session.scalars(select(ClipProposalRecord).where(ClipProposalRecord.workspace_id == workspace_id,
                ClipProposalRecord.mapping_id == mapping_id, ClipProposalRecord.source_file_id == source_file_id,
                ClipProposalRecord.state == "active").order_by(ClipProposalRecord.rank, ClipProposalRecord.id)).all()
            return tuple(self._decode(row) for row in rows)
