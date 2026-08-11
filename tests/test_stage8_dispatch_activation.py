from datetime import datetime, timedelta, timezone
import pytest

from app.application.remote_dispatch_activation import DispatchMode, RemoteDispatchActivationService, RemoteDispatchRunner, RemoteDispatchScheduleGate
from app.application.publishing_integration import PublishingIntegrationController
from app.database.session import create_database, create_session_factory
from app.repositories.remote_dispatch_activations import RemoteDispatchActivationRepository


def service(tmp_path, now):
    url=f"sqlite:///{tmp_path / 'activation.db'}"; create_database(url)
    return RemoteDispatchActivationService(repository=RemoteDispatchActivationRepository(create_session_factory(url)), now=lambda: now)


def test_offline_default_activation_requires_every_gate_and_is_per_account(tmp_path):
    now=datetime(2026,1,1,tzinfo=timezone.utc); gates=service(tmp_path,now)
    assert gates.state("w","a").mode is DispatchMode.OFFLINE
    with pytest.raises(ValueError, match="incomplete"): gates.activate_youtube_pilot(workspace_id="w",account_id="a",channel_id="c",credential_ready=True,transport_ready=True,governance_ready=False,expires_at=now+timedelta(minutes=1))
    item=gates.activate_youtube_pilot(workspace_id="w",account_id="a",channel_id="c",credential_ready=True,transport_ready=True,governance_ready=True,expires_at=now+timedelta(minutes=1))
    assert item.mode=="pilot_enabled" and gates.can_dispatch(workspace_id="w",platform="youtube",account_id="a",channel_id="c")
    assert not gates.can_dispatch(workspace_id="w",platform="youtube",account_id="other",channel_id="c")


def test_pause_expiry_shutdown_and_recovery_fail_closed_idempotently(tmp_path):
    now=datetime(2026,1,1,tzinfo=timezone.utc); gates=service(tmp_path,now)
    gates.activate_youtube_pilot(workspace_id="w",account_id="a",channel_id="c",credential_ready=True,transport_ready=True,governance_ready=True,expires_at=now+timedelta(minutes=1))
    assert gates.emergency_disable("w","a").mode=="pilot_paused"; assert gates.emergency_disable("w","a").safe_reason=="emergency_stop"
    assert not gates.can_dispatch(workspace_id="w",platform="youtube",account_id="a",channel_id="c")
    assert gates.shutdown("w","a").mode=="shutdown"; assert gates.recover("w","a").mode=="recovery"


def test_runner_uses_activation_gate_before_orchestrator_and_never_runs_after_shutdown(tmp_path):
    now=datetime(2026,1,1,tzinfo=timezone.utc); gates=service(tmp_path,now); calls=[]
    class Orchestrator:
        is_shutdown=False
        def dispatch(self,e): calls.append(e); return e
        def shutdown(self): self.is_shutdown=True
    runner=RemoteDispatchRunner(activation=gates,orchestrator=Orchestrator(),resolve_account=lambda _: ("a","c"),workspace_id="w")
    assert runner.tick(("entry",))==() and not calls
    gates.activate_youtube_pilot(workspace_id="w",account_id="a",channel_id="c",credential_ready=True,transport_ready=True,governance_ready=True,expires_at=now+timedelta(minutes=1))
    assert runner.tick(("entry",))==("entry",); runner.shutdown(); assert runner.tick(("again",))==()


def test_schedule_gate_and_persisted_audit_fail_closed_until_the_same_account_is_activated(tmp_path):
    now=datetime(2026,1,1,tzinfo=timezone.utc); events=[]
    class Audit:
        def record(self, *args, **kwargs): events.append((args, kwargs))
    url=f"sqlite:///{tmp_path / 'activation.db'}"; create_database(url)
    gates=RemoteDispatchActivationService(repository=RemoteDispatchActivationRepository(create_session_factory(url)), audit=Audit(), now=lambda: now)
    gate=RemoteDispatchScheduleGate(activation=gates, resolve_account=lambda _: ("a","c"), workspace_id="w")
    assert not gate(object())
    gates.activate_youtube_pilot(workspace_id="w",account_id="a",channel_id="c",credential_ready=True,transport_ready=True,governance_ready=True,expires_at=now+timedelta(minutes=1))
    assert gate(object()) and events and "credential" not in repr(events).casefold()
    restored=RemoteDispatchActivationService(repository=RemoteDispatchActivationRepository(create_session_factory(url)), now=lambda: now)
    assert restored.state("w","a").mode is DispatchMode.PILOT_ENABLED


def test_runner_revalidates_readiness_and_never_dispatches_when_preflight_is_blocked(tmp_path):
    now=datetime(2026,1,1,tzinfo=timezone.utc); gates=service(tmp_path,now); calls=[]
    class Orchestrator:
        is_shutdown=False
        def dispatch(self, entry): calls.append(entry); return entry
        def shutdown(self): self.is_shutdown=True
    gates.activate_youtube_pilot(workspace_id="w",account_id="a",channel_id="c",credential_ready=True,transport_ready=True,governance_ready=True,expires_at=now+timedelta(minutes=1))
    runner=RemoteDispatchRunner(activation=gates,orchestrator=Orchestrator(),resolve_account=lambda _: ("a","c"),workspace_id="w",preflight=lambda _entry: False)
    assert runner.tick(("entry",)) == ()
    assert calls == []


def test_activation_expiry_persists_a_fail_closed_pause_and_activation_is_idempotent(tmp_path):
    now=datetime(2026,1,1,tzinfo=timezone.utc); gates=service(tmp_path,now)
    expires=now+timedelta(minutes=1)
    first=gates.activate_youtube_pilot(workspace_id="w",account_id="a",channel_id="c",credential_ready=True,transport_ready=True,governance_ready=True,expires_at=expires)
    second=gates.activate_youtube_pilot(workspace_id="w",account_id="a",channel_id="c",credential_ready=True,transport_ready=True,governance_ready=True,expires_at=expires)
    assert first.id == second.id
    expired=RemoteDispatchActivationService(repository=gates.repository, now=lambda: now+timedelta(minutes=2))
    assert not expired.can_dispatch(workspace_id="w",platform="youtube",account_id="a",channel_id="c")
    assert expired.state("w","a").mode is DispatchMode.PILOT_PAUSED


def test_publishing_controller_exposes_safe_dispatch_status_and_only_a_pause_action():
    class Queue:
        class Repository:
            def list(self, _workspace): return ()
        repository=Repository()
    class Orchestrator:
        def shutdown(self): pass
    paused=[]
    controller=PublishingIntegrationController(
        workspace_id="w", queue=Queue(), orchestrator=Orchestrator(),
        dispatch_state=lambda: type("State", (), {"message": "Remote publishing is disabled."})(),
        pause_dispatch=lambda: paused.append(True),
    )
    assert controller.refresh().dispatch_status == "Remote publishing is disabled."
    assert controller.pause_remote_dispatch().message == "Remote publishing paused."
    assert paused == [True]
