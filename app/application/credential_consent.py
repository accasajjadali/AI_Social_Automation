"""Explicit local consent boundary; it does not start OAuth or publishing."""
from dataclasses import dataclass


@dataclass(frozen=True)
class CredentialConsentState:
    accepted: bool = False
    message: str = "Review local credential storage before connecting an account."


class CredentialConsentController:
    """Records only user acknowledgement, never OAuth data or credentials."""
    def __init__(self): self.state = CredentialConsentState()
    def accept(self) -> CredentialConsentState:
        self.state = CredentialConsentState(True, "Credentials stay in Windows Credential Manager on this device. Connecting does not enable publishing.")
        return self.state
    def cancel(self) -> CredentialConsentState:
        self.state = CredentialConsentState(False, "Account connection was cancelled. No credential was stored.")
        return self.state
