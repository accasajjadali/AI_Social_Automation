"""Opt-in local scheduler for approved private YouTube folder uploads."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from app.application.folder_routing import MappingFileState
from app.domain.publishing import PublishingPlatform


_CONFIG_KEY = "youtube_scheduled_private_uploads"


class FolderScheduledPrivateUploadError(ValueError):
    """Sanitized automatic-private-upload failure."""


@dataclass(frozen=True)
class FolderScheduledPrivateUploadStatus:
    enabled: bool
    message: str
    public_enabled: bool = False


@dataclass(frozen=True)
class FolderScheduledPrivateUploadEvent:
    mapping_id: str
    source_file_id: str
    state: str
    message: str


class FolderScheduledPrivateUploadService:
    """Upload only due, approved folder renders as private while the app runs."""

    def __init__(
        self,
        *,
        workspace_id,
        routing,
        preparation,
        uploader,
        render_scheduler,
        now=None,
    ):
        self.workspace_id = workspace_id
        self.routing = routing
        self.preparation = preparation
        self.uploader = uploader
        self.render_scheduler = render_scheduler
        self.now = now or (lambda: datetime.now(timezone.utc))

    def status(self, mapping_id: str) -> FolderScheduledPrivateUploadStatus:
        mapping = self.routing.get_mapping(self.workspace_id, mapping_id)
        if mapping is None:
            return FolderScheduledPrivateUploadStatus(False, "The folder mapping is unavailable.")
        settings = mapping.configuration.get(_CONFIG_KEY, {})
        enabled = bool(
            isinstance(settings, dict)
            and settings.get("enabled") is True
            and settings.get("user_confirmed") is True
            and settings.get("privacy") == "private"
            and settings.get("execution_mode") == "local_desktop"
            and isinstance(settings.get("verified_pilot_video_id"), str)
            and bool(settings.get("verified_pilot_video_id"))
        )
        public_enabled = bool(
            enabled
            and settings.get("publish_mode") == "scheduled_public"
            and settings.get("user_confirmed_public") is True
        )
        if public_enabled:
            message = (
                "Enabled: approved videos upload privately in advance and YouTube makes "
                "them PUBLIC at their assigned time."
            )
        elif enabled:
            message = (
                "Enabled: approved videos upload as PRIVATE at their local schedule while "
                "this app and laptop are running."
            )
        else:
            message = "Disabled: scheduled videos will not upload automatically."
        return FolderScheduledPrivateUploadStatus(enabled, message, public_enabled)

    def enable(self, mapping_id: str, source_file_id: str, *, confirmed: bool):
        if confirmed is not True:
            raise FolderScheduledPrivateUploadError("Explicit confirmation is required.")
        mapping = self.routing.get_mapping(self.workspace_id, mapping_id)
        if (
            mapping is None
            or not mapping.enabled
            or mapping.platform is not PublishingPlatform.YOUTUBE
        ):
            raise FolderScheduledPrivateUploadError(
                "An enabled YouTube folder mapping is required."
            )
        pilot = self.preparation.status(mapping_id, source_file_id)
        if (
            pilot is None
            or pilot.upload_status != "completed"
            or pilot.youtube_privacy_status != "private"
            or not pilot.youtube_video_id
            or pilot.social_account_id != mapping.account_id
        ):
            raise FolderScheduledPrivateUploadError(
                "Verify one completed private YouTube pilot for this mapping first."
            )
        configuration = dict(mapping.configuration)
        configuration[_CONFIG_KEY] = {
            "enabled": True,
            "user_confirmed": True,
            "privacy": "private",
            "execution_mode": "local_desktop",
            "verified_pilot_video_id": pilot.youtube_video_id,
        }
        self.routing.update_mapping_configuration(
            self.workspace_id, mapping_id, configuration
        )
        return self.status(mapping_id)

    def enable_public(self, mapping_id: str, source_file_id: str, *, confirmed: bool):
        """Upgrade an already verified private mapping to native YouTube scheduling."""
        if confirmed is not True:
            raise FolderScheduledPrivateUploadError("Explicit public-publishing confirmation is required.")
        private_status = self.status(mapping_id)
        if not private_status.enabled:
            # Reuse the exact pilot/account verification performed by enable().
            self.enable(mapping_id, source_file_id, confirmed=True)
        mapping = self.routing.get_mapping(self.workspace_id, mapping_id)
        configuration = dict(mapping.configuration)
        settings = dict(configuration.get(_CONFIG_KEY, {}))
        settings.update({
            "publish_mode": "scheduled_public",
            "user_confirmed_public": True,
        })
        configuration[_CONFIG_KEY] = settings
        self.routing.update_mapping_configuration(
            self.workspace_id, mapping_id, configuration
        )
        return self.status(mapping_id)

    def disable(self, mapping_id: str):
        mapping = self.routing.get_mapping(self.workspace_id, mapping_id)
        if mapping is None:
            raise FolderScheduledPrivateUploadError("The folder mapping is unavailable.")
        configuration = dict(mapping.configuration)
        settings = dict(configuration.get(_CONFIG_KEY, {}))
        settings["enabled"] = False
        configuration[_CONFIG_KEY] = settings
        self.routing.update_mapping_configuration(
            self.workspace_id, mapping_id, configuration
        )
        return self.status(mapping_id)

    def tick(self) -> tuple[FolderScheduledPrivateUploadEvent, ...]:
        """Process due work once; interrupted uploads are never retried automatically."""

        current = self.now()
        events = []
        for mapping in self.routing.list_mappings(self.workspace_id):
            if (
                not mapping.enabled
                or mapping.platform is not PublishingPlatform.YOUTUBE
                or not self.status(mapping.id).enabled
            ):
                continue
            for source in self.routing.list_source_files(self.workspace_id, mapping.id):
                schedule = self.render_scheduler.status(mapping.id, source.id)
                automatic = self.status(mapping.id)
                if schedule is None or schedule.state != "pending":
                    continue
                due_at = self._utc(schedule.due_at)
                if not automatic.public_enabled and due_at > self._utc(current):
                    continue
                if automatic.public_enabled and due_at <= self._utc(current):
                    events.append(FolderScheduledPrivateUploadEvent(
                        mapping.id,
                        source.id,
                        "blocked",
                        "The public posting time was missed. Assign a new future schedule before uploading.",
                    ))
                    continue
                try:
                    upload = self.preparation.status(mapping.id, source.id)
                    if upload is None:
                        upload = self.preparation.prepare(mapping.id, source.id)
                    if upload.upload_status == "completed":
                        result = upload
                    elif upload.upload_status == "pending" and not upload.attempt_count:
                        result = self.uploader.execute_once(
                            mapping.id,
                            source.id,
                            confirmed=True,
                            publish_at=due_at if automatic.public_enabled else None,
                        )
                    else:
                        events.append(FolderScheduledPrivateUploadEvent(
                            mapping.id,
                            source.id,
                            "blocked",
                            "This scheduled private upload requires manual review and was not retried.",
                        ))
                        continue
                    self._complete_schedule(schedule)
                    self._mark_published(source)
                    message = (
                        f"Private upload completed; YouTube will make it PUBLIC at {due_at.isoformat()}: {result.youtube_video_id}"
                        if automatic.public_enabled
                        else f"Private YouTube upload completed: {result.youtube_video_id}"
                    )
                    events.append(FolderScheduledPrivateUploadEvent(
                        mapping.id,
                        source.id,
                        "completed",
                        message,
                    ))
                except Exception:
                    events.append(FolderScheduledPrivateUploadEvent(
                        mapping.id,
                        source.id,
                        "failed",
                        "Scheduled private upload did not complete safely; automatic retry is disabled.",
                    ))
        return tuple(events)

    def _complete_schedule(self, schedule):
        if schedule.state == "completed":
            return schedule
        now = self.now()
        schedule.state = "dispatched"
        schedule.dispatched_at = now
        schedule.claim_token = None
        self.render_scheduler.scheduler.repository.save(schedule)
        return self.render_scheduler.scheduler.complete(schedule.id)

    def _mark_published(self, source):
        path = {
            MappingFileState.DISCOVERED: (
                MappingFileState.QUEUED,
                MappingFileState.PROCESSING,
                MappingFileState.RENDERED,
                MappingFileState.SCHEDULED,
                MappingFileState.PUBLISHED,
            ),
            MappingFileState.FAILED: (
                MappingFileState.QUEUED,
                MappingFileState.PROCESSING,
                MappingFileState.RENDERED,
                MappingFileState.SCHEDULED,
                MappingFileState.PUBLISHED,
            ),
            MappingFileState.QUEUED: (
                MappingFileState.PROCESSING,
                MappingFileState.RENDERED,
                MappingFileState.SCHEDULED,
                MappingFileState.PUBLISHED,
            ),
            MappingFileState.PROCESSING: (
                MappingFileState.RENDERED,
                MappingFileState.SCHEDULED,
                MappingFileState.PUBLISHED,
            ),
            MappingFileState.RENDERED: (
                MappingFileState.SCHEDULED,
                MappingFileState.PUBLISHED,
            ),
            MappingFileState.SCHEDULED: (MappingFileState.PUBLISHED,),
            MappingFileState.PUBLISHED: (),
        }.get(source.state, ())
        item = source
        for state in path:
            item = self.routing.transition_source_file(
                self.workspace_id,
                item.id,
                state,
                remote_post_id=(
                    self.preparation.status(item.mapping_id, item.id).youtube_video_id
                    if state is MappingFileState.PUBLISHED
                    else None
                ),
            )
        return item

    @staticmethod
    def _utc(value):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
