"""Fail-closed per-account activation and deterministic dispatch runner."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import StrEnum
from uuid import uuid4

from app.database.models import RemoteDispatchActivation


class DispatchMode(StrEnum):
    OFFLINE = "offline"; PILOT_PAUSED = "pilot_paused"; PILOT_ENABLED = "pilot_enabled"; SHUTDOWN = "shutdown"; RECOVERY = "recovery"


@dataclass(frozen=True)
class DispatchActivationState:
    mode: DispatchMode = DispatchMode.OFFLINE
    message: str = "Remote publishing is disabled."
    expires_at: datetime | None = None
    active_work: int = 0


class RemoteDispatchActivationService:
    """One account/platform policy; activation never changes global defaults."""
    def __init__(self, *, repository, audit=None, now=None):
        self.repository, self.audit, self.now = repository, audit, now or (lambda: datetime.now(timezone.utc))

    def activate_youtube_pilot(self, *, workspace_id, account_id, channel_id, credential_ready, transport_ready,
                               governance_ready, expires_at):
        if not all(isinstance(v, str) and v.strip() for v in (workspace_id, account_id, channel_id)):
            raise ValueError("Workspace, account, and channel identifiers are required.")
        if not all(isinstance(v, bool) for v in (credential_ready, transport_ready, governance_ready)):
            raise ValueError("Activation readiness values must be boolean.")
        if not isinstance(expires_at, datetime) or expires_at.tzinfo is None or expires_at <= self.now():
            raise ValueError("Pilot activation expiry must be in the future.")
        if not (credential_ready and transport_ready and governance_ready):
            raise ValueError("Pilot activation prerequisites are incomplete.")
        item = self.repository.get(workspace_id, "youtube", account_id)
        if item is None:
            item = RemoteDispatchActivation(id=f"dispatch-{uuid4()}", workspace_id=workspace_id, platform="youtube", account_id=account_id, channel_id=channel_id)
        elif item.channel_id != channel_id:
            raise ValueError("Activated channel does not match the approved account.")
        item.mode, item.expires_at, item.safe_reason = DispatchMode.PILOT_ENABLED.value, expires_at, "explicit_pilot_activation"
        result = self.repository.save(item); self._audit("remote_dispatch_activated", result); return result

    def pause(self, workspace_id, account_id, reason="user_paused"):
        return self._set(workspace_id, account_id, DispatchMode.PILOT_PAUSED, reason)
    def emergency_disable(self, workspace_id, account_id):
        return self._set(workspace_id, account_id, DispatchMode.PILOT_PAUSED, "emergency_stop")
    def shutdown(self, workspace_id, account_id):
        return self._set(workspace_id, account_id, DispatchMode.SHUTDOWN, "shutdown")
    def recover(self, workspace_id, account_id):
        return self._set(workspace_id, account_id, DispatchMode.RECOVERY, "restart_recovery")

    def can_dispatch(self, *, workspace_id, platform, account_id, channel_id, shutdown=False):
        item = self.repository.get(workspace_id, platform, account_id)
        if shutdown or item is None or item.mode != DispatchMode.PILOT_ENABLED.value or item.platform != "youtube" or item.channel_id != channel_id:
            return False
        expiry = item.expires_at
        if expiry is not None and expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if expiry is None or expiry <= self.now():
            if item.mode == DispatchMode.PILOT_ENABLED.value: self._set(workspace_id, account_id, DispatchMode.PILOT_PAUSED, "activation_expired")
            return False
        return True

    def state(self, workspace_id, account_id):
        item = self.repository.get(workspace_id, "youtube", account_id)
        if item is None: return DispatchActivationState()
        mode = DispatchMode(item.mode)
        return DispatchActivationState(mode, "Remote publishing is disabled." if mode is not DispatchMode.PILOT_ENABLED else "Controlled YouTube pilot dispatch is enabled.", item.expires_at)

    def _set(self, workspace_id, account_id, mode, reason):
        item = self.repository.get(workspace_id, "youtube", account_id)
        if item is None: raise ValueError("Remote dispatch activation is unavailable.")
        if item.mode == mode.value and item.safe_reason == reason: return item
        item.mode, item.safe_reason = mode.value, reason
        result = self.repository.save(item); self._audit("remote_dispatch_" + mode.value, result); return result
    def _audit(self, event, item):
        if self.audit is not None: self.audit.record(event, item.id, {"platform": item.platform, "account_id": item.account_id, "mode": item.mode, "reason": item.safe_reason}, workspace_id=item.workspace_id)


class RemoteDispatchRunner:
    """One composition-owned tick seam; no threads and no global enablement."""
    def __init__(self, *, activation, orchestrator, resolve_account, workspace_id, preflight=None):
        self.activation, self.orchestrator, self.resolve_account, self.workspace_id = activation, orchestrator, resolve_account, workspace_id
        # The caller owns the actual account/credential/preflight checks.  This
        # seam deliberately fails closed when that check cannot be completed.
        self.preflight = preflight or (lambda _entry: True)
        self._shutdown = False
    def tick(self, entries):
        if self._shutdown: return ()
        results=[]
        for entry in entries:
            try:
                account, channel_id = self.resolve_account(entry)
                if not self.preflight(entry):
                    continue
            except Exception:
                # Readiness failures are local, non-mutating skips.  The
                # orchestrator remains responsible for a queue item's safe
                # terminal transition once it has acquired that item.
                continue
            if not self.activation.can_dispatch(workspace_id=self.workspace_id, platform="youtube", account_id=account, channel_id=channel_id, shutdown=self.orchestrator.is_shutdown): continue
            result=self.orchestrator.dispatch(entry)
            if result is not None: results.append(result)
        return tuple(results)
    def shutdown(self):
        self._shutdown=True; self.orchestrator.shutdown()


class RemoteDispatchScheduleGate:
    """Scheduler seam: due work is not enqueued unless its owner is activated."""
    def __init__(self, *, activation, resolve_account, workspace_id, is_shutdown=lambda: False):
        self.activation, self.resolve_account, self.workspace_id, self.is_shutdown = activation, resolve_account, workspace_id, is_shutdown
    def __call__(self, schedule):
        account, channel_id = self.resolve_account(schedule)
        return self.activation.can_dispatch(workspace_id=self.workspace_id, platform="youtube", account_id=account, channel_id=channel_id, shutdown=self.is_shutdown())
