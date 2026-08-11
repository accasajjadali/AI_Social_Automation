"""Deterministic, offline transcript moment analysis for review before rendering."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256

from app.application.transcripts import Transcript, TranscriptSegment


@dataclass(frozen=True)
class MomentAnalysisPolicy:
    """Explicit, platform-independent selection limits for a single analysis run."""

    version: str = "fp05-v1"
    fixed_duration_seconds: float | None = None
    automatic_count: int = 3
    automatic_duration_seconds: float = 30.0
    minimum_duration_seconds: float = 10.0
    maximum_duration_seconds: float = 60.0
    intro_exclusion_seconds: float = 0.0
    outro_exclusion_seconds: float = 0.0
    minimum_spacing_seconds: float = 2.0
    maximum_proposals: int = 5

    def __post_init__(self) -> None:
        if not self.version.strip():
            raise ValueError("Analysis policy version is required.")
        if self.fixed_duration_seconds is not None and self.fixed_duration_seconds <= 0:
            raise ValueError("Fixed clip duration must be positive.")
        if self.automatic_count < 1 or self.maximum_proposals < 1:
            raise ValueError("At least one proposal must be permitted.")
        if self.minimum_duration_seconds <= 0 or self.maximum_duration_seconds < self.minimum_duration_seconds:
            raise ValueError("Clip duration limits are invalid.")
        if self.automatic_duration_seconds < self.minimum_duration_seconds or self.automatic_duration_seconds > self.maximum_duration_seconds:
            raise ValueError("Automatic clip duration is outside the safe limits.")
        if min(self.intro_exclusion_seconds, self.outro_exclusion_seconds, self.minimum_spacing_seconds) < 0:
            raise ValueError("Exclusions and spacing cannot be negative.")

    @property
    def requested_duration_seconds(self) -> float:
        value = self.fixed_duration_seconds if self.fixed_duration_seconds is not None else self.automatic_duration_seconds
        return min(self.maximum_duration_seconds, max(self.minimum_duration_seconds, value))

    @property
    def requested_count(self) -> int:
        return min(self.maximum_proposals, 1 if self.fixed_duration_seconds is not None else self.automatic_count)


@dataclass(frozen=True)
class ClipProposal:
    id: str
    start_seconds: float
    end_seconds: float
    score: float
    score_components: tuple[tuple[str, float], ...]
    reasons: tuple[str, ...]
    transcript_excerpt: str
    hook_candidate: str
    warnings: tuple[str, ...] = ()
    rank: int = 0

    def __post_init__(self) -> None:
        if not self.id or self.start_seconds < 0 or self.end_seconds <= self.start_seconds:
            raise ValueError("Clip proposal timing is invalid.")
        if self.rank < 1 or not self.transcript_excerpt.strip():
            raise ValueError("Clip proposal evidence is invalid.")

    @property
    def duration_seconds(self) -> float:
        return self.end_seconds - self.start_seconds


class MomentAnalysisError(ValueError):
    """Safe, actionable validation error without transcript/provider content."""


class DeterministicMomentAnalyzer:
    """Ranks transcript segments with documented lexical/timing signals only."""

    @staticmethod
    def _score(segment: TranscriptSegment) -> tuple[float, tuple[tuple[str, float], ...], tuple[str, ...]]:
        words = tuple(word.strip(".,!?;:\"").casefold() for word in segment.text.split())
        word_score = min(len(words), 30) / 30.0
        hook_words = {"how", "why", "what", "best", "secret", "mistake", "tip", "because", "first"}
        hook_score = 1.0 if hook_words.intersection(words) else 0.0
        question_score = 0.5 if "?" in segment.text else 0.0
        components = (("word_density", round(word_score, 4)), ("hook_language", hook_score), ("question", question_score))
        reasons = ["Contains a concise spoken idea."]
        if hook_score:
            reasons.append("Contains hook-oriented language.")
        if question_score:
            reasons.append("Contains a question that can invite attention.")
        return round(sum(value for _, value in components), 4), components, tuple(reasons)

    @staticmethod
    def _excerpt(segments: tuple[TranscriptSegment, ...], start: float, end: float) -> str:
        text = " ".join(segment.text.strip() for segment in segments if segment.end_seconds > start and segment.start_seconds < end)
        return " ".join(text.split())

    def analyze(self, transcript: Transcript, source_duration_seconds: float, policy: MomentAnalysisPolicy) -> tuple[ClipProposal, ...]:
        if source_duration_seconds <= 0:
            raise MomentAnalysisError("Source duration is unavailable.")
        if not transcript.segments or not transcript.text.strip():
            raise MomentAnalysisError("A completed transcript with speech is required.")
        usable_end = source_duration_seconds - policy.outro_exclusion_seconds
        if usable_end - policy.intro_exclusion_seconds < policy.minimum_duration_seconds:
            return ()
        candidates: list[tuple[float, TranscriptSegment, tuple[tuple[str, float], ...], tuple[str, ...], float, float]] = []
        for segment in transcript.segments:
            if segment.start_seconds < 0 or segment.end_seconds > source_duration_seconds or segment.end_seconds <= segment.start_seconds:
                raise MomentAnalysisError("Transcript timing is invalid for this source.")
            score, components, reasons = self._score(segment)
            desired = policy.requested_duration_seconds
            start = max(policy.intro_exclusion_seconds, segment.start_seconds - desired / 4)
            end = min(usable_end, start + desired)
            start = max(policy.intro_exclusion_seconds, end - desired)
            if end - start < policy.minimum_duration_seconds:
                continue
            candidates.append((score, segment, components, reasons, start, end))
        selected: list[tuple[float, TranscriptSegment, tuple[tuple[str, float], ...], tuple[str, ...], float, float]] = []
        for candidate in sorted(candidates, key=lambda item: (-item[0], item[1].start_seconds, item[1].end_seconds, item[1].text)):
            _, _, _, _, start, end = candidate
            if any(start < prior_end + policy.minimum_spacing_seconds and end > prior_start - policy.minimum_spacing_seconds for *_, prior_start, prior_end in selected):
                continue
            selected.append(candidate)
            if len(selected) >= policy.requested_count:
                break
        proposals: list[ClipProposal] = []
        for rank, (score, segment, components, reasons, start, end) in enumerate(selected, 1):
            excerpt = self._excerpt(transcript.segments, start, end)
            identity = f"{transcript.source_fingerprint}|{policy.version}|{start:.3f}|{end:.3f}|{excerpt}"
            proposals.append(ClipProposal(
                sha256(identity.encode("utf-8")).hexdigest()[:32], start, end, score, components, reasons,
                excerpt, segment.text.strip(), (), rank,
            ))
        return tuple(proposals)


class MomentAnalysisService:
    """Application boundary joining persisted transcript/probe evidence to proposals."""

    def __init__(self, sessions, proposal_repository, analyzer: DeterministicMomentAnalyzer | None = None):
        self._sessions = sessions
        self._proposals = proposal_repository
        self._analyzer = analyzer or DeterministicMomentAnalyzer()

    def analyze_completed(self, workspace_id: str, mapping_id: str, source_file_id: str,
                          policy: MomentAnalysisPolicy, run_id: str | None = None) -> tuple[ClipProposal, ...]:
        """Return safe validation errors rather than exposing stored/provider data."""
        import json
        from sqlalchemy import select
        from app.database.models import FolderSourceFileRecord, TranscriptRecord
        from app.repositories.transcripts import TranscriptRepository

        with self._sessions() as session:
            source = session.scalar(select(FolderSourceFileRecord).where(
                FolderSourceFileRecord.workspace_id == workspace_id,
                FolderSourceFileRecord.mapping_id == mapping_id,
                FolderSourceFileRecord.id == source_file_id,
            ))
            transcript = session.scalar(select(TranscriptRecord).where(
                TranscriptRecord.workspace_id == workspace_id,
                TranscriptRecord.mapping_id == mapping_id,
                TranscriptRecord.source_file_id == source_file_id,
                TranscriptRecord.state == "completed",
            ).order_by(TranscriptRecord.updated_at.desc(), TranscriptRecord.id.desc()))
            if source is None or transcript is None:
                raise MomentAnalysisError("A completed current transcript is required.")
            if transcript.source_fingerprint != source.source_fingerprint:
                raise MomentAnalysisError("The transcript is stale and must be reacquired.")
            try:
                duration = float(json.loads(source.probe_json or "{}")["duration_seconds"])
                content = TranscriptRepository(self._sessions)._decode(transcript)
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
                raise MomentAnalysisError("Technical media evidence is unavailable.") from error
            transcript_id = transcript.id
            fingerprint = source.source_fingerprint
        proposals = self._analyzer.analyze(content, duration, policy)
        return self._proposals.save(workspace_id, mapping_id, source_file_id, run_id, transcript_id,
                                    fingerprint, policy.version, proposals)
