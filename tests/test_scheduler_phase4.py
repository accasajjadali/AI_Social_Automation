"""Phase 4 scheduler services use fakes: no real database, clock, or network."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from types import SimpleNamespace
import pytest
from app.services.schedules import ScheduleService
from app.cli import build_parser


class Repo:
    def __init__(self): self.created=[]
    def create(self, **data):
        item=SimpleNamespace(id=f"schedule-{len(self.created)}", status="active", is_active=True, **data)
        self.created.append(item); return item


class Workspaces:
    def membership(self, *args): return None


class Services:
    def __init__(self):
        self.workspaces=Workspaces()
        self.projects=SimpleNamespace(resolve=lambda *args: None)
        self.users=SimpleNamespace(get=lambda *args: None)
        self.queue=SimpleNamespace(enqueue=lambda *args, **kwargs: SimpleNamespace(id="job-1"))


@pytest.fixture
def context():
    repo=Repo(); services=Services(); svc=ScheduleService(repo, SimpleNamespace(), services)
    user=SimpleNamespace(id="user", is_active=True, is_superuser=True)
    workspace=SimpleNamespace(id="workspace", slug="workspace")
    project=SimpleNamespace(id="project", workspace_id="workspace", slug="project")
    account=SimpleNamespace(id="account", workspace_id="workspace")
    return svc, repo, user, workspace, project, account


def test_valid_one_time_schedule(context):
    svc, repo, user, ws, project, account=context
    item=svc.create_once(user, ws, project, "Once", "America/Los_Angeles", "2027-01-01 09:00", "scheduled_publish_placeholder", {"message":"x"}, account)
    assert item.schedule_type == "one_time" and item.next_run_at.tzinfo is not None


def test_valid_recurring_schedule(context):
    svc, repo, user, ws, project, account=context
    item=svc.create_recurring(user, ws, project, "Daily", "Europe/London", "FREQ=DAILY;BYHOUR=9", "scheduled_publish_placeholder", {})
    assert item.schedule_type == "recurring" and item.recurrence_rule.startswith("FREQ=")


def test_los_angeles_timezone_loads():
    assert ZoneInfo("America/Los_Angeles").key == "America/Los_Angeles"


@pytest.mark.parametrize("timezone_name", ["Bad/Zone", "", "UTC/Nope"])
def test_invalid_timezone_rejected(context, timezone_name):
    svc, _, user, ws, project, _=context
    with pytest.raises(ValueError, match=f"Invalid IANA timezone: {timezone_name}"):
        svc.create_once(user, ws, project, "Bad", timezone_name, "2027-01-01 09:00", "scheduled_publish_placeholder", {})


@pytest.mark.parametrize("rule", ["NOT-A-RRULE", "FREQ=NOPE", "BYDAY=ZZ"])
def test_invalid_rrule_rejected(context, rule):
    svc, _, user, ws, project, _=context
    with pytest.raises(ValueError, match=f"Invalid recurrence rule: {rule}"):
        svc.create_recurring(user, ws, project, "Bad", "UTC", rule, "scheduled_publish_placeholder", {})


def test_invalid_job_type_rejected(context):
    svc, _, user, ws, project, _=context
    with pytest.raises(ValueError, match="Unsupported schedule job type: upload_youtube"):
        svc.create_once(user, ws, project, "Bad", "UTC", "2027-01-01 09:00", "upload_youtube", {})


def test_project_workspace_isolation(context):
    svc, _, user, ws, project, _=context; project.workspace_id="other"
    with pytest.raises(ValueError, match="Project does not belong to workspace"):
        svc.create_once(user, ws, project, "Bad", "UTC", "2027-01-01 09:00", "scheduled_publish_placeholder", {})


def test_account_workspace_isolation(context):
    svc, _, user, ws, project, account=context; account.workspace_id="other"
    with pytest.raises(ValueError, match="Account does not belong to workspace"):
        svc.create_once(user, ws, project, "Bad", "UTC", "2027-01-01 09:00", "scheduled_publish_placeholder", {}, account)


@pytest.mark.parametrize("argv", [
    ["schedule","list","--workspace","w"], ["schedule","show","--workspace","w","id"],
    ["schedule","pause","--workspace","w","id"], ["schedule","resume","--workspace","w","id"],
    ["schedule","cancel","--workspace","w","id"], ["schedule","remove","--workspace","w","id"],
    ["scheduler","run-once"], ["scheduler","run-batch","--limit","2"],
])
def test_schedule_cli_parsers(argv):
    assert build_parser().parse_args(argv).command in {"schedule", "scheduler"}
