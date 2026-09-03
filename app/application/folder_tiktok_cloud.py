"""Automatic TikTok cloud staging for approved folder-to-publish renders."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json

from app.application.folder_routing import MappingFileState
from app.application.tiktok_cloud_schedule import TikTokCloudScheduler, TikTokCloudScheduleError


CONFIG_TARGET = "AI-Media-Studio-TikTok-Cloud"


class FolderTikTokCloudError(ValueError):
    pass


@dataclass(frozen=True)
class FolderTikTokCloudStatus:
    enabled: bool
    public_enabled: bool
    message: str


@dataclass(frozen=True)
class FolderTikTokCloudEvent:
    mapping_id: str
    source_file_id: str | None
    state: str
    message: str


def _decode(raw: bytes) -> dict:
    encoding = "utf-16-le" if b"\x00" in raw else "utf-8"
    value = json.loads(raw.decode(encoding).rstrip("\x00"))
    required = {"worker_url", "desktop_token", "r2_endpoint", "r2_access_key", "r2_secret_key", "account_ids"}
    if not isinstance(value, dict) or not required.issubset(value):
        raise FolderTikTokCloudError("TikTok cloud credentials are incomplete.")
    return value


class FolderTikTokCloudService:
    def __init__(self, *, workspace_id, routing, reviews, renderer, render_scheduler, credential_backend):
        self.workspace_id = workspace_id
        self.routing = routing
        self.reviews = reviews
        self.renderer = renderer
        self.render_scheduler = render_scheduler
        self.credentials = credential_backend

    def _configuration(self):
        raw = self.credentials.read(CONFIG_TARGET)
        if not raw:
            raise FolderTikTokCloudError("Complete TikTok cloud setup once before enabling automation.")
        return _decode(raw)

    def _client(self, configuration):
        return TikTokCloudScheduler(
            worker_url=configuration["worker_url"],
            desktop_token=configuration["desktop_token"],
            r2_endpoint=configuration["r2_endpoint"],
            r2_access_key=configuration["r2_access_key"],
            r2_secret_key=configuration["r2_secret_key"],
        )

    def status(self, mapping_id):
        mapping = self.routing.get_mapping(self.workspace_id, mapping_id)
        if mapping is None or mapping.platform.value != "tiktok":
            return None
        settings = dict(mapping.configuration.get("tiktok_cloud", {}))
        enabled = bool(settings.get("enabled", False))
        try:
            self._configuration()
            ready = True
        except Exception:
            ready = False
        message = "Cloud scheduler ON — approved videos will publish publicly while this PC is off; original source files remain in the main folder." if enabled and ready else "TikTok cloud setup is ready but disabled." if ready else "TikTok cloud credentials require one-time setup."
        return FolderTikTokCloudStatus(enabled and ready, enabled and ready, message)

    def enable_public(self, mapping_id, *, confirmed):
        if confirmed is not True:
            raise FolderTikTokCloudError("Explicit public TikTok confirmation is required.")
        mapping = self.routing.get_mapping(self.workspace_id, mapping_id)
        if mapping is None or mapping.platform.value != "tiktok":
            raise FolderTikTokCloudError("Select a TikTok folder mapping.")
        configuration = self._configuration()
        account_id = configuration["account_ids"].get(mapping.destination_identity)
        if not isinstance(account_id, int) or account_id <= 0:
            raise FolderTikTokCloudError("The mapped TikTok account is not configured for MuAPI.")
        values = dict(mapping.configuration)
        values["tiktok_cloud"] = {**dict(values.get("tiktok_cloud", {})), "enabled": True, "jobs": dict(values.get("tiktok_cloud", {}).get("jobs", {}))}
        autopilot = dict(values.get("folder_autopilot", {}))
        autopilot.pop("archive_folder", None)
        autopilot.update({
            "enabled": True,
            "user_confirmed": True,
            "source_retention": "keep",
            "failures": dict(autopilot.get("failures", {})),
        })
        values["folder_autopilot"] = autopilot
        self.routing.update_mapping_configuration(self.workspace_id, mapping_id, values)
        return self.status(mapping_id)

    def disable(self, mapping_id):
        mapping = self.routing.get_mapping(self.workspace_id, mapping_id)
        if mapping is None or mapping.platform.value != "tiktok":
            raise FolderTikTokCloudError("Select a TikTok folder mapping.")
        values = dict(mapping.configuration)
        values["tiktok_cloud"] = {**dict(values.get("tiktok_cloud", {})), "enabled": False}
        self.routing.update_mapping_configuration(self.workspace_id, mapping_id, values)
        return self.status(mapping_id)

    def tick(self, mapping_id):
        mapping = self.routing.get_mapping(self.workspace_id, mapping_id)
        status = self.status(mapping_id)
        if mapping is None or not status or not status.enabled:
            return ()
        configuration = self._configuration()
        client = self._client(configuration)
        account_id = int(configuration["account_ids"][mapping.destination_identity])
        settings = dict(mapping.configuration.get("tiktok_cloud", {}))
        jobs = dict(settings.get("jobs", {}))
        events = []

        for source_id, job in tuple(jobs.items()):
            if job.get("status") == "completed":
                continue
            try:
                remote = client.status(job["job_id"])
                job["status"] = remote.status
                if remote.status in {"cancelled", "canceled"}:
                    source = next(
                        (
                            item
                            for item in self.routing.list_source_files(
                                self.workspace_id, mapping_id
                            )
                            if item.id == source_id
                        ),
                        None,
                    )
                    review = self.reviews.get(
                        self.workspace_id, mapping_id, source_id
                    )
                    render = self.renderer.current_completed(
                        self.workspace_id, mapping_id, source_id
                    )
                    original_slot = job.get("scheduled_at")
                    if (
                        source is None
                        or review is None
                        or not review.approved
                        or render is None
                        or not original_slot
                    ):
                        events.append(FolderTikTokCloudEvent(
                            mapping_id, source_id, "waiting",
                            "Cancelled cloud job retained while the full-screen vertical replacement is prepared.",
                        ))
                        continue
                    scheduled_at = datetime.fromisoformat(
                        str(original_slot).replace("Z", "+00:00")
                    )
                    caption = " ".join(
                        (review.draft.title.strip(), *review.draft.hashtags)
                    ).strip()[:150]
                    result = client.schedule(
                        video_path=render.output_path,
                        account_id=account_id,
                        title=caption,
                        scheduled_at=scheduled_at,
                    )
                    self._advance_to_scheduled(source)
                    jobs[source_id] = {
                        "job_id": result.job_id,
                        "status": result.status,
                        "scheduled_at": result.scheduled_at,
                    }
                    events.append(FolderTikTokCloudEvent(
                        mapping_id, source_id, "scheduled",
                        "Full-screen vertical replacement returned to its original TikTok slot.",
                    ))
                    continue
                if remote.status == "completed":
                    source = next((x for x in self.routing.list_source_files(self.workspace_id, mapping_id) if x.id == source_id), None)
                    if source and source.state is MappingFileState.SCHEDULED:
                        self.routing.transition_source_file(self.workspace_id, source_id, MappingFileState.PUBLISHED, remote_post_id=remote.publish_id or remote.job_id)
                    events.append(FolderTikTokCloudEvent(mapping_id, source_id, "published", "TikTok confirmed the scheduled public post."))
            except Exception:
                events.append(FolderTikTokCloudEvent(mapping_id, source_id, "waiting", "TikTok cloud confirmation is still pending."))

        for source in self.routing.list_source_files(self.workspace_id, mapping_id):
            if source.id in jobs or source.state in {MappingFileState.PUBLISHED, MappingFileState.SKIPPED, MappingFileState.DUPLICATE}:
                continue
            review = self.reviews.get(self.workspace_id, mapping_id, source.id)
            render = self.renderer.current_completed(self.workspace_id, mapping_id, source.id)
            schedule = self.render_scheduler.status(mapping_id, source.id)
            if review is None or not review.approved or render is None or schedule is None:
                continue
            caption = " ".join((review.draft.title.strip(), *review.draft.hashtags)).strip()[:150]
            try:
                result = client.schedule(video_path=render.output_path, account_id=account_id, title=caption, scheduled_at=schedule.due_at)
                self._advance_to_scheduled(source)
                jobs[source.id] = {"job_id": result.job_id, "status": result.status, "scheduled_at": result.scheduled_at}
                events.append(FolderTikTokCloudEvent(mapping_id, source.id, "scheduled", "AI metadata and the assigned slot were sent to the TikTok cloud scheduler."))
            except TikTokCloudScheduleError as error:
                events.append(FolderTikTokCloudEvent(
                    mapping_id, source.id, "failed",
                    f"{error} The source remains available.",
                ))
            except Exception:
                events.append(FolderTikTokCloudEvent(
                    mapping_id, source.id, "failed",
                    "TikTok cloud staging did not complete; the source remains available.",
                ))

        latest = self.routing.get_mapping(self.workspace_id, mapping_id)
        values = dict(latest.configuration)
        values["tiktok_cloud"] = {**dict(values.get("tiktok_cloud", {})), "enabled": True, "jobs": jobs}
        self.routing.update_mapping_configuration(self.workspace_id, mapping_id, values)
        return tuple(events)

    def _advance_to_scheduled(self, source):
        current = source.state
        for next_state in (MappingFileState.QUEUED, MappingFileState.PROCESSING, MappingFileState.RENDERED, MappingFileState.SCHEDULED):
            if current is next_state:
                continue
            allowed = {
                MappingFileState.DISCOVERED: MappingFileState.QUEUED,
                MappingFileState.FAILED: MappingFileState.QUEUED,
                MappingFileState.QUEUED: MappingFileState.PROCESSING,
                MappingFileState.PROCESSING: MappingFileState.RENDERED,
                MappingFileState.RENDERED: MappingFileState.SCHEDULED,
            }
            target = allowed.get(current)
            if target is None:
                break
            self.routing.transition_source_file(self.workspace_id, source.id, target)
            current = target
            if current is MappingFileState.SCHEDULED:
                break
