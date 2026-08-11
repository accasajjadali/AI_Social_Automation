import pytest
from pathlib import Path
from tempfile import TemporaryDirectory
from sqlalchemy import select

from app.application.folder_routing import FolderAccountMapping, MappingSourceFile, SourceFolder
from app.application.moment_analysis import (
    DeterministicMomentAnalyzer,
    MomentAnalysisError,
    MomentAnalysisPolicy,
    MomentAnalysisService,
)
from app.application.transcripts import Transcript, TranscriptSegment
from app.database.models import ClipProposalRecord, TranscriptRecord
from app.domain.publishing import PublishingPlatform
from app.repositories.moment_proposals import ClipProposalRepository
from app.repositories.transcripts import TranscriptRepository
from tests.test_folder_to_publish_persistence import _repository


def _transcript(fingerprint="fingerprint"):
    segments = (
        TranscriptSegment(5, 12, "Why this first practical tip matters?"),
        TranscriptSegment(35, 43, "A concise explanation of the best approach."),
        TranscriptSegment(70, 78, "Another useful practical example for viewers."),
    )
    return Transcript(fingerprint, "en", " ".join(item.text for item in segments), segments, "fixture")


def test_deterministic_fixed_minute_selection_clamps_and_explains():
    analyzer = DeterministicMomentAnalyzer()
    policy = MomentAnalysisPolicy(fixed_duration_seconds=60, minimum_duration_seconds=10, maximum_duration_seconds=60,
                                  intro_exclusion_seconds=2, outro_exclusion_seconds=3)
    first = analyzer.analyze(_transcript(), 100, policy)
    assert first == analyzer.analyze(_transcript(), 100, policy)
    assert len(first) == 1 and first[0].duration_seconds == 60
    assert first[0].start_seconds >= 2 and first[0].end_seconds <= 97
    assert first[0].score_components and first[0].reasons and first[0].hook_candidate


def test_automatic_selection_honours_count_spacing_and_safe_errors():
    analyzer = DeterministicMomentAnalyzer()
    proposals = analyzer.analyze(_transcript(), 100, MomentAnalysisPolicy(automatic_count=3, automatic_duration_seconds=12,
        minimum_duration_seconds=10, maximum_duration_seconds=20, minimum_spacing_seconds=2))
    assert [item.rank for item in proposals] == list(range(1, len(proposals) + 1))
    assert all(not (right.start_seconds < left.end_seconds + 2 and right.end_seconds > left.start_seconds - 2)
               for left in proposals for right in proposals if left.id != right.id)
    with pytest.raises(MomentAnalysisError, match="completed transcript"):
        analyzer.analyze(Transcript("x", "en", "", (), "fixture"), 100, MomentAnalysisPolicy())
    assert analyzer.analyze(_transcript(), 5, MomentAnalysisPolicy()) == ()
    with pytest.raises(MomentAnalysisError, match="duration"):
        analyzer.analyze(_transcript(), 0, MomentAnalysisPolicy())


def _persistence(tmp_path):
    routing, sessions, _database = _repository(tmp_path)
    routing.create_folder(SourceFolder("folder", "workspace-a", "D:/Videos", "Source"))
    routing.create_mapping(FolderAccountMapping("map-a", "workspace-a", "folder", "account-a", PublishingPlatform.YOUTUBE, "channel-a", "profile-a"))
    source = routing.get_or_create_source_file(MappingSourceFile("source-a", "workspace-a", "map-a", "fingerprint", "D:/Videos/a.mp4"))
    routing.record_probe("workspace-a", source.id, {"duration_seconds": 100}, "eligible")
    transcript = _transcript()
    TranscriptRepository(sessions).save_completed("workspace-a", "map-a", source.id, None, transcript)
    with sessions() as session:
        transcript_id = session.scalar(select(TranscriptRecord.id).where(TranscriptRecord.source_file_id == source.id))
    return sessions, source, transcript_id


def _dispose(sessions) -> None:
    sessions.kw["bind"].dispose()


def test_proposals_are_idempotent_superseded_and_mapping_isolated():
    with TemporaryDirectory(prefix="fp05-", dir=Path.cwd()) as directory:
        sessions, source, transcript_id = _persistence(Path(directory))
        try:
            proposals = DeterministicMomentAnalyzer().analyze(_transcript(), 100, MomentAnalysisPolicy(automatic_count=2, automatic_duration_seconds=12, minimum_duration_seconds=10, maximum_duration_seconds=20))
            repository = ClipProposalRepository(sessions)
            saved = repository.save("workspace-a", "map-a", source.id, None, transcript_id, "fingerprint", "v1", proposals)
            assert repository.save("workspace-a", "map-a", source.id, None, transcript_id, "fingerprint", "v1", proposals) == saved
            assert repository.list_active("workspace-a", "map-a", source.id) == saved
            replacement = DeterministicMomentAnalyzer().analyze(
                _transcript(), 100,
                MomentAnalysisPolicy(version="v2", automatic_count=2, automatic_duration_seconds=12,
                                     minimum_duration_seconds=10, maximum_duration_seconds=20),
            )
            repository.save("workspace-a", "map-a", source.id, None, transcript_id, "fingerprint", "v2", replacement)
            with sessions() as session:
                assert session.scalars(select(ClipProposalRecord).where(ClipProposalRecord.state == "superseded")).all()
            with pytest.raises(ValueError, match="evidence"):
                repository.save("workspace-a", "wrong-map", source.id, None, transcript_id, "fingerprint", "v3", proposals)
        finally:
            _dispose(sessions)


def test_service_uses_current_persisted_evidence_and_sanitizes_missing_probe():
    with TemporaryDirectory(prefix="fp05-", dir=Path.cwd()) as directory:
        sessions, source, _transcript_id = _persistence(Path(directory))
        try:
            repository = ClipProposalRepository(sessions)
            service = MomentAnalysisService(sessions, repository)
            policy = MomentAnalysisPolicy(automatic_count=1, automatic_duration_seconds=12, minimum_duration_seconds=10, maximum_duration_seconds=20)
            assert service.analyze_completed("workspace-a", "map-a", source.id, policy)
            with sessions.begin() as session:
                row = session.get(__import__("app.database.models", fromlist=["FolderSourceFileRecord"]).FolderSourceFileRecord, source.id)
                row.probe_json = "{}"
            with pytest.raises(MomentAnalysisError, match="Technical media evidence"):
                service.analyze_completed("workspace-a", "map-a", source.id, policy)
        finally:
            _dispose(sessions)
