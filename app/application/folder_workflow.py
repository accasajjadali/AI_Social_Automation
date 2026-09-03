"""Mapping-scoped local Folder-to-Publish workflow orchestration.

The controller is intentionally transport-free.  Stage execution is injected so
the desktop can display truthful unavailable states while deterministic local
workers can drive the same lifecycle in tests or future local integrations.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from app.application.folder_routing import AutomationRunState, FolderAutomationRun, MappingFileState
from app.application.folder_scheduled_private_uploads import FolderScheduledPrivateUploadError
from app.application.folder_youtube_pilot import FolderYouTubePilotError
from app.application.video_vision_analysis import VideoVisionAnalysisError, VideoVisionDraft


AUTOPILOT_RETRY_REVISION = 2


class FolderWorkflowError(ValueError):
    """Sanitized workflow error safe for desktop presentation."""


@dataclass(frozen=True)
class WorkflowItem:
    mapping_id: str
    account_id: str
    source_file_id: str
    source_state: str
    eligibility: str
    safe_error: str | None = None


@dataclass(frozen=True)
class VideoReview:
    draft: VideoVisionDraft
    approved: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None
    approved_at: datetime | None = None


@dataclass(frozen=True)
class FolderBatchResult:
    analyzed: int = 0
    approved: int = 0
    rendered: int = 0
    scheduled: int = 0
    failed: int = 0


@dataclass(frozen=True)
class FolderAutopilotEvent:
    mapping_id: str
    source_file_id: str | None
    state: str
    message: str


class FolderWorkflowController:
    """One mapping at a time; repeated starts reuse one local active run."""

    def __init__(self, routing, scanner, workspace_id: str, processor=None, slot_planner=None, vision_analysis=None, reviews=None, approved_renderer=None, render_scheduler=None, youtube_pilot=None, private_pilot_upload=None, scheduled_private_uploads=None, tiktok_cloud=None):
        self._routing, self._scanner, self._workspace_id, self._processor = routing, scanner, workspace_id, processor
        self._slot_planner = slot_planner
        self._vision_analysis = vision_analysis
        self._reviews = reviews
        self._approved_renderer = approved_renderer
        self._render_scheduler = render_scheduler
        self._youtube_pilot = youtube_pilot
        self._private_pilot_upload = private_pilot_upload
        self._scheduled_private_uploads = scheduled_private_uploads
        self._tiktok_cloud = tiktok_cloud

    def mappings(self):
        return self._routing.list_mappings(self._workspace_id)

    def refresh(self, mapping_id: str) -> tuple[WorkflowItem, ...]:
        mapping = self._routing.get_mapping(self._workspace_id, mapping_id)
        if mapping is None:
            raise FolderWorkflowError("The selected folder mapping is unavailable.")
        return tuple(
            WorkflowItem(mapping.id, mapping.account_id, source.id, source.state.value, self._eligibility(source.id), source.safe_error_code)
            for source in self._routing.list_source_files(self._workspace_id, mapping.id)
        )

    def scan(self, mapping_id: str):
        if self._routing.get_mapping(self._workspace_id, mapping_id) is None:
            raise FolderWorkflowError("The selected folder mapping is unavailable.")
        return self._scanner.scan_mapping(self._workspace_id, mapping_id)

    def start(self, mapping_id: str, source_file_id: str) -> FolderAutomationRun:
        mapping = self._routing.get_mapping(self._workspace_id, mapping_id)
        source = next((item for item in self._routing.list_source_files(self._workspace_id, mapping_id) if item.id == source_file_id), None)
        if mapping is None or source is None:
            raise FolderWorkflowError("The selected video is unavailable for this mapping.")
        if not mapping.enabled:
            raise FolderWorkflowError("This folder mapping is paused.")
        review = self.review(mapping_id, source_file_id)
        if review is None or not review.approved:
            raise FolderWorkflowError("Approve the reviewed video draft before continuing.")
        active = next((run for run in self._routing.list_runs(self._workspace_id, mapping_id) if run.state in {AutomationRunState.CREATED, AutomationRunState.RUNNING}), None)
        if active is not None:
            if source.state in {MappingFileState.DISCOVERED, MappingFileState.FAILED}:
                self._routing.transition_source_file(
                    self._workspace_id, source.id, MappingFileState.QUEUED
                )
            return active
        if source.state not in {MappingFileState.DISCOVERED, MappingFileState.FAILED}:
            raise FolderWorkflowError("This video cannot be started from its current state.")
        run = self._routing.create_run(FolderAutomationRun(uuid4().hex, self._workspace_id, mapping_id, AutomationRunState.CREATED))
        if source.state is MappingFileState.DISCOVERED:
            self._routing.transition_source_file(self._workspace_id, source.id, MappingFileState.QUEUED)
        if self._processor is not None:
            try:
                self._processor.run(self._workspace_id, mapping, source, run)
            except Exception as error:
                # Do not surface arbitrary tool/provider text.
                raise FolderWorkflowError("Local processing could not be started. Review the video status and retry.") from error
        return run

    def analyze(self, mapping_id: str, source_file_id: str) -> VideoReview:
        """Analyze only one selected source without changing media or workflow state."""
        if self._vision_analysis is None:
            raise FolderWorkflowError("Local video analysis is unavailable.")
        mapping, source = self._selection(mapping_id, source_file_id)
        try:
            folder = self._routing.get_folder(
                self._workspace_id, mapping.source_folder_id
            )
            content_context = mapping.configuration.get("content_context", "")
            if not isinstance(content_context, str):
                content_context = ""
            draft = self._vision_analysis.analyze(
                source.source_path,
                channel_context=(
                    f"{mapping.platform.value} channel {mapping.destination_identity}. "
                    f"Content series: {folder.label if folder is not None else 'unspecified'}. "
                    f"{content_context.strip()[:1000]}"
                ).strip(),
            )
        except VideoVisionAnalysisError as error:
            raise FolderWorkflowError(str(error)) from error
        except Exception as error:
            raise FolderWorkflowError("The selected video could not be analyzed locally. Confirm Ollama is running and retry.") from error
        if self._reviews is None:
            raise FolderWorkflowError("Local video review persistence is unavailable.")
        try:
            return self._review(self._reviews.save_draft(self._workspace_id, mapping_id, source_file_id, draft))
        except Exception as error:
            raise FolderWorkflowError("The local video analysis draft could not be saved.") from error

    def review(self, mapping_id: str, source_file_id: str) -> VideoReview | None:
        self._selection(mapping_id, source_file_id)
        if self._reviews is None:
            return None
        try:
            stored = self._reviews.get(self._workspace_id, mapping_id, source_file_id)
            return None if stored is None else self._review(stored)
        except Exception as error:
            raise FolderWorkflowError("The saved video review is invalid. Regenerate the local analysis.") from error

    def update_review(self, mapping_id: str, source_file_id: str, values) -> VideoReview:
        self._selection(mapping_id, source_file_id)
        if self.review(mapping_id, source_file_id) is None:
            raise FolderWorkflowError("Analyze the selected video before editing its review.")
        try:
            draft = VideoVisionDraft.from_mapping(values)
        except Exception as error:
            raise FolderWorkflowError("Complete every review field with valid tags and hashtags.") from error
        try:
            return self._review(self._reviews.save_draft(self._workspace_id, mapping_id, source_file_id, draft))
        except Exception as error:
            raise FolderWorkflowError("The video review could not be saved.") from error

    def approve(self, mapping_id: str, source_file_id: str, values) -> VideoReview:
        self._selection(mapping_id, source_file_id)
        if self.review(mapping_id, source_file_id) is None:
            raise FolderWorkflowError("Analyze the selected video before approval.")
        try:
            draft = VideoVisionDraft.from_mapping(values)
            return self._review(self._reviews.approve(self._workspace_id, mapping_id, source_file_id, draft))
        except Exception as error:
            raise FolderWorkflowError("The video review could not be approved.") from error

    def analyze_all(self, mapping_id: str) -> FolderBatchResult:
        """Analyze every unreviewed, unpublished source for one exact mapping."""
        mapping = self._routing.get_mapping(self._workspace_id, mapping_id)
        if mapping is None or not mapping.enabled:
            raise FolderWorkflowError("The selected folder mapping is unavailable or paused.")
        analyzed = failed = 0
        for source in self._routing.list_source_files(self._workspace_id, mapping_id):
            if source.state is MappingFileState.PUBLISHED:
                continue
            try:
                if self.review(mapping_id, source.id) is None:
                    self.analyze(mapping_id, source.id)
                    analyzed += 1
            except FolderWorkflowError:
                failed += 1
        return FolderBatchResult(analyzed=analyzed, failed=failed)

    def approve_and_prepare_all_reviewed(
        self, mapping_id: str, *, confirmed: bool
    ) -> FolderBatchResult:
        """One explicit approval prepares all current reviewed videos locally."""
        if confirmed is not True:
            raise FolderWorkflowError("Explicit batch approval is required.")
        mapping = self._routing.get_mapping(self._workspace_id, mapping_id)
        if mapping is None or not mapping.enabled:
            raise FolderWorkflowError("The selected folder mapping is unavailable or paused.")
        approved = rendered = scheduled = failed = 0
        for source in self._routing.list_source_files(self._workspace_id, mapping_id):
            if source.state is MappingFileState.PUBLISHED:
                continue
            try:
                review = self.review(mapping_id, source.id)
                if review is None:
                    continue
                if not review.approved:
                    self._reviews.approve(
                        self._workspace_id, mapping_id, source.id, review.draft
                    )
                    approved += 1
                if self._approved_renderer.current_completed(
                    self._workspace_id, mapping_id, source.id
                ) is None:
                    self.render_approved(mapping_id, source.id)
                    rendered += 1
                if self.rendered_schedule_status(mapping_id, source.id) is None:
                    self.schedule_rendered(mapping_id, source.id)
                    scheduled += 1
            except Exception:
                failed += 1
        return FolderBatchResult(
            approved=approved,
            rendered=rendered,
            scheduled=scheduled,
            failed=failed,
        )

    def render_approved(self, mapping_id: str, source_file_id: str, *, progress=None):
        self._selection(mapping_id, source_file_id)
        if self._approved_renderer is None:
            raise FolderWorkflowError("Approved local rendering is unavailable.")
        try:
            return self._approved_renderer.render(self._workspace_id, mapping_id, source_file_id, progress=progress)
        except Exception as error:
            raise FolderWorkflowError("Approved video rendering did not complete safely.") from error

    def render_status(self, mapping_id: str, source_file_id: str):
        self._selection(mapping_id, source_file_id)
        return None if self._approved_renderer is None else self._approved_renderer.status(self._workspace_id, mapping_id, source_file_id)

    def schedule_rendered(self, mapping_id: str, source_file_id: str):
        self._selection(mapping_id, source_file_id)
        if self._render_scheduler is None:
            raise FolderWorkflowError("Approved-render scheduling is unavailable.")
        try:
            return self._render_scheduler.schedule(mapping_id, source_file_id)
        except Exception as error:
            raise FolderWorkflowError(
                "The approved rendered video could not be assigned to a local schedule."
            ) from error

    def rendered_schedule_status(self, mapping_id: str, source_file_id: str):
        self._selection(mapping_id, source_file_id)
        if self._render_scheduler is None:
            return None
        try:
            return self._render_scheduler.status(mapping_id, source_file_id)
        except Exception as error:
            raise FolderWorkflowError(
                "The approved rendered video schedule is unavailable."
            ) from error

    def prepare_youtube_pilot(self, mapping_id: str, source_file_id: str):
        self._selection(mapping_id, source_file_id)
        if self._youtube_pilot is None:
            raise FolderWorkflowError("Private YouTube pilot preparation is unavailable.")
        try:
            return self._youtube_pilot.prepare(mapping_id, source_file_id)
        except FolderYouTubePilotError as error:
            raise FolderWorkflowError(str(error)) from error
        except Exception as error:
            raise FolderWorkflowError(
                "The private YouTube pilot could not be prepared safely."
            ) from error

    def youtube_pilot_status(self, mapping_id: str, source_file_id: str):
        self._selection(mapping_id, source_file_id)
        if self._youtube_pilot is None:
            return None
        try:
            return self._youtube_pilot.status(mapping_id, source_file_id)
        except Exception as error:
            raise FolderWorkflowError(
                "The private YouTube pilot status is unavailable."
            ) from error

    def private_pilot_upload_readiness(self, mapping_id: str, source_file_id: str):
        self._selection(mapping_id, source_file_id)
        if self._private_pilot_upload is None:
            return False, "Private YouTube upload is unavailable."
        try:
            return self._private_pilot_upload.readiness(mapping_id, source_file_id)
        except Exception:
            return False, "Private YouTube upload readiness is unavailable."

    def upload_private_pilot(self, mapping_id: str, source_file_id: str, *, confirmed: bool):
        self._selection(mapping_id, source_file_id)
        if self._private_pilot_upload is None:
            raise FolderWorkflowError("Private YouTube upload is unavailable.")
        try:
            return self._private_pilot_upload.execute_once(
                mapping_id, source_file_id, confirmed=confirmed
            )
        except Exception as error:
            raise FolderWorkflowError(
                "The private YouTube pilot did not complete safely. Review its status before any retry."
            ) from error

    def scheduled_private_upload_status(self, mapping_id: str):
        mapping = self._routing.get_mapping(self._workspace_id, mapping_id)
        if mapping is not None and mapping.platform.value == "tiktok":
            return None if self._tiktok_cloud is None else self._tiktok_cloud.status(mapping_id)
        if self._scheduled_private_uploads is None:
            return None
        return self._scheduled_private_uploads.status(mapping_id)

    def enable_scheduled_private_uploads(
        self, mapping_id: str, source_file_id: str, *, confirmed: bool
    ):
        self._selection(mapping_id, source_file_id)
        if self._scheduled_private_uploads is None:
            raise FolderWorkflowError("Scheduled private YouTube uploads are unavailable.")
        try:
            return self._scheduled_private_uploads.enable(
                mapping_id, source_file_id, confirmed=confirmed
            )
        except FolderScheduledPrivateUploadError as error:
            raise FolderWorkflowError(str(error)) from error
        except Exception as error:
            raise FolderWorkflowError(
                "Scheduled private YouTube uploads could not be enabled safely."
            ) from error

    def enable_scheduled_public_publishing(
        self, mapping_id: str, source_file_id: str, *, confirmed: bool
    ):
        mapping, _source = self._selection(mapping_id, source_file_id)
        if mapping.platform.value == "tiktok":
            if self._tiktok_cloud is None:
                raise FolderWorkflowError("TikTok cloud scheduling is unavailable.")
            try:
                return self._tiktok_cloud.enable_public(mapping_id, confirmed=confirmed)
            except Exception as error:
                raise FolderWorkflowError(str(error)) from error
        if self._scheduled_private_uploads is None:
            raise FolderWorkflowError("Scheduled YouTube publishing is unavailable.")
        try:
            return self._scheduled_private_uploads.enable_public(
                mapping_id, source_file_id, confirmed=confirmed
            )
        except FolderScheduledPrivateUploadError as error:
            raise FolderWorkflowError(str(error)) from error
        except Exception as error:
            raise FolderWorkflowError(
                "Scheduled public YouTube publishing could not be enabled safely."
            ) from error

    def disable_scheduled_private_uploads(self, mapping_id: str):
        mapping = self._routing.get_mapping(self._workspace_id, mapping_id)
        if mapping is not None and mapping.platform.value == "tiktok":
            if self._tiktok_cloud is None:
                raise FolderWorkflowError("TikTok cloud scheduling is unavailable.")
            return self._tiktok_cloud.disable(mapping_id)
        if self._scheduled_private_uploads is None:
            raise FolderWorkflowError("Scheduled private YouTube uploads are unavailable.")
        try:
            return self._scheduled_private_uploads.disable(mapping_id)
        except FolderScheduledPrivateUploadError as error:
            raise FolderWorkflowError(str(error)) from error
        except Exception as error:
            raise FolderWorkflowError(
                "Scheduled private YouTube uploads could not be disabled safely."
            ) from error

    def tick_scheduled_private_uploads(self):
        if self._scheduled_private_uploads is None:
            return ()
        try:
            return self._scheduled_private_uploads.tick()
        except Exception as error:
            raise FolderWorkflowError(
                "Scheduled private YouTube processing did not complete safely."
            ) from error

    def tick_folder_autopilot(self, mapping_id: str):
        """Prepare one unscheduled source, dispatch scheduled uploads, then retain confirmations.

        A persisted scheduled-public opt-in is the durable user approval for this
        zero-touch path.  Failed local work remains in the source folder and is
        retried at most three times automatically.
        """
        mapping = self._routing.get_mapping(self._workspace_id, mapping_id)
        automatic = self.scheduled_private_upload_status(mapping_id)
        if mapping is None or not mapping.enabled or not automatic or not automatic.public_enabled:
            return ()

        events = []
        try:
            self.scan(mapping_id)
        except Exception:
            return (FolderAutopilotEvent(mapping_id, None, "failed", "Automatic folder scan did not complete; source files remain unchanged."),)

        mapping = self._routing.get_mapping(self._workspace_id, mapping_id)
        settings = dict(mapping.configuration.get("folder_autopilot", {}))
        failures = dict(settings.get("failures", {}))
        if settings.get("retry_revision") != AUTOPILOT_RETRY_REVISION:
            failures = {}
        candidate = None
        cloud_jobs = dict(
            mapping.configuration.get("tiktok_cloud", {}).get("jobs", {})
        )
        for source in self._routing.list_source_files(self._workspace_id, mapping_id):
            cloud_job = dict(cloud_jobs.get(source.id, {}))
            replacing_cancelled_render = (
                source.state is MappingFileState.SCHEDULED
                and cloud_job.get("status") in {"cancelled", "canceled"}
            )
            if (
                source.state
                not in {MappingFileState.DISCOVERED, MappingFileState.QUEUED}
                and not replacing_cancelled_render
            ):
                continue
            if (
                not replacing_cancelled_render
                and self.rendered_schedule_status(mapping_id, source.id) is not None
            ):
                continue
            if int(failures.get(source.id, 0)) >= 3:
                continue
            candidate = source
            break

        if candidate is not None:
            try:
                review = self.review(mapping_id, candidate.id)
                if review is None:
                    review = self.analyze(mapping_id, candidate.id)
                if not review.approved:
                    self._reviews.approve(
                        self._workspace_id, mapping_id, candidate.id, review.draft
                    )
                if self._approved_renderer.current_completed(
                    self._workspace_id, mapping_id, candidate.id
                ) is None:
                    self.render_approved(mapping_id, candidate.id)
                candidate_job = dict(cloud_jobs.get(candidate.id, {}))
                preserving_cancelled_slot = (
                    candidate.state is MappingFileState.SCHEDULED
                    and candidate_job.get("status") in {"cancelled", "canceled"}
                )
                if (
                    not preserving_cancelled_slot
                    and self.rendered_schedule_status(mapping_id, candidate.id) is None
                ):
                    self.schedule_rendered(mapping_id, candidate.id)
                failures.pop(candidate.id, None)
                message = (
                    "Automatic workflow regenerated the vertical render while preserving its original TikTok slot."
                    if preserving_cancelled_slot
                    else "Automatic workflow analyzed, approved, rendered, and assigned the next free posting slot."
                )
                events.append(FolderAutopilotEvent(
                    mapping_id, candidate.id, "prepared", message,
                ))
            except Exception:
                failures[candidate.id] = int(failures.get(candidate.id, 0)) + 1
                events.append(FolderAutopilotEvent(
                    mapping_id, candidate.id, "failed",
                    "Automatic preparation did not complete. The source remains in the input folder.",
                ))
            self._save_autopilot_failures(mapping_id, failures)

        if mapping.platform.value == "tiktok":
            if self._tiktok_cloud is not None:
                events.extend(self._tiktok_cloud.tick(mapping_id))
        else:
            events.extend(self.tick_scheduled_private_uploads())
        events.extend(self._retain_confirmed_sources(mapping_id))
        return tuple(events)

    def tick_all_folder_autopilots(self):
        """Drive every enabled automatic mapping, independent of the selected UI row."""
        public_mappings = []
        private_enabled = False
        for mapping in self._routing.list_mappings(self._workspace_id):
            if not mapping.enabled:
                continue
            automatic = self.scheduled_private_upload_status(mapping.id)
            if not automatic or not automatic.enabled:
                continue
            if automatic.public_enabled:
                public_mappings.append(mapping)
            else:
                private_enabled = True

        events = []
        for mapping in public_mappings:
            events.extend(self.tick_folder_autopilot(mapping.id))
        if private_enabled and not public_mappings:
            events.extend(self.tick_scheduled_private_uploads())
        return tuple(events)

    def _save_autopilot_failures(self, mapping_id: str, failures):
        mapping = self._routing.get_mapping(self._workspace_id, mapping_id)
        configuration = dict(mapping.configuration)
        settings = dict(configuration.get("folder_autopilot", {}))
        settings.pop("archive_folder", None)
        settings.update({
            "enabled": True,
            "user_confirmed": True,
            "source_retention": "keep",
            "retry_revision": AUTOPILOT_RETRY_REVISION,
            "failures": failures,
        })
        configuration["folder_autopilot"] = settings
        self._routing.update_mapping_configuration(
            self._workspace_id, mapping_id, configuration
        )

    def _retain_confirmed_sources(self, mapping_id: str):
        """Record confirmed delivery while preserving the original source file."""
        mapping = self._routing.get_mapping(self._workspace_id, mapping_id)
        events = []
        for source in self._routing.list_source_files(self._workspace_id, mapping_id):
            if source.state is not MappingFileState.PUBLISHED or not source.remote_post_id:
                continue
            current = Path(source.source_path)
            if not current.is_file():
                continue
            events.append(FolderAutopilotEvent(
                mapping_id, source.id, "retained",
                f"{mapping.platform.value.title()} publishing confirmed; original source retained in the main folder.",
            ))
        return tuple(events)

    def _archive_confirmed_sources(self, mapping_id: str):
        """Compatibility alias for deployments that still call the old helper."""
        return self._retain_confirmed_sources(mapping_id)

    @staticmethod
    def _review(stored):
        return VideoReview(stored.draft, stored.approved, stored.created_at, stored.updated_at, stored.approved_at)

    def _selection(self, mapping_id: str, source_file_id: str):
        mapping = self._routing.get_mapping(self._workspace_id, mapping_id)
        source = next(
            (item for item in self._routing.list_source_files(self._workspace_id, mapping_id) if item.id == source_file_id),
            None,
        )
        if mapping is None or source is None:
            raise FolderWorkflowError("The selected video is unavailable for this mapping.")
        return mapping, source

    def schedule_policy(self, mapping_id: str):
        if self._slot_planner is None:
            raise FolderWorkflowError("Mapping schedule planning is unavailable.")
        try:
            return self._slot_planner.policy_for(mapping_id)
        except Exception as error:
            raise FolderWorkflowError("The mapping schedule could not be resolved.") from error

    def configure_schedule(
        self,
        mapping_id: str,
        *,
        timezone_name: str,
        slots,
        execution_mode: str = "local_desktop",
        missed_slot_policy: str = "skip",
    ):
        """Persist a validated recurring policy on one exact folder/account mapping."""
        from app.scheduler.folder_slots import MappingSchedulePolicy

        mapping = self._routing.get_mapping(self._workspace_id, mapping_id)
        if mapping is None:
            raise FolderWorkflowError("The selected folder mapping is unavailable.")
        try:
            policy = MappingSchedulePolicy(
                timezone_name=timezone_name.strip(),
                slots=tuple(slots),
                execution_mode=execution_mode,
                missed_slot_policy=missed_slot_policy,
            )
            configuration = dict(mapping.configuration)
            configuration["schedule_policy"] = {
                "timezone": policy.timezone_name,
                "slots": list(policy.slots),
                "execution_mode": policy.execution_mode.value,
                "missed_slots": policy.missed_slot_policy,
            }
            return self._routing.update_mapping_configuration(
                self._workspace_id, mapping_id, configuration
            )
        except Exception as error:
            raise FolderWorkflowError(
                "Schedule settings are invalid. Use a valid timezone and 24-hour HH:MM times."
            ) from error

    def schedule_preview(self, mapping_id: str, *, count: int = 4):
        if self._slot_planner is None:
            raise FolderWorkflowError("Mapping schedule planning is unavailable.")
        try:
            return self._slot_planner.plan(mapping_id, count=count)
        except Exception as error:
            raise FolderWorkflowError("The mapping schedule could not be resolved.") from error

    def schedule_notice(self, mapping_id: str) -> str:
        if self._slot_planner is None:
            return "Local scheduling is unavailable."
        try:
            return self._slot_planner.policy_for(mapping_id).reliability_label
        except Exception:
            return "The mapping schedule is unavailable."

    def pause(self, mapping_id: str):
        return self._routing.set_mapping_enabled(self._workspace_id, mapping_id, False)

    def resume(self, mapping_id: str):
        return self._routing.set_mapping_enabled(self._workspace_id, mapping_id, True)

    def _eligibility(self, source_file_id: str) -> str:
        # The repository remains the source of truth; this lookup never crosses mappings.
        for mapping in self._routing.list_mappings(self._workspace_id, include_retired=True):
            for source in self._routing.list_source_files(self._workspace_id, mapping.id):
                if source.id == source_file_id:
                    return getattr(source, "eligibility", "pending")
        return "pending"
