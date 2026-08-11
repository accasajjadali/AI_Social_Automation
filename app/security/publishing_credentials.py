"""Qt-free credential boundaries for publishing; no operating-system access."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol
import sys

from app.domain.publishing import PublishingAccountReference, PublishingDomainError


class CredentialError(PublishingDomainError):
    """Safe credential-boundary failure without secret contents."""


def _identifier(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CredentialError(f"{field_name} is required.")
    return value


@dataclass(frozen=True)
class CredentialReference:
    """Stable secret-free identity for one configured account credential."""

    credential_id: str
    account: PublishingAccountReference

    def __post_init__(self) -> None:
        object.__setattr__(self, "credential_id", _identifier(self.credential_id, "Credential identifier"))
        if not isinstance(self.account, PublishingAccountReference):
            raise CredentialError("Credential reference requires a publishing account reference.")

    def to_dict(self) -> dict[str, object]:
        return {"credential_id": self.credential_id, "account": self.account.to_dict()}

    @classmethod
    def from_dict(cls, value: object) -> "CredentialReference":
        if not isinstance(value, dict) or set(value) != {"credential_id", "account"}:
            raise CredentialError("Malformed credential reference.")
        return cls(_identifier(value["credential_id"], "Credential identifier"), PublishingAccountReference.from_dict(value["account"]))


class CredentialAvailability(StrEnum):
    AVAILABLE = "available"
    MISSING = "missing"
    UNAVAILABLE = "unavailable"
    CORRUPT = "corrupt"
    KEY_UNAVAILABLE = "key_unavailable"


@dataclass(frozen=True)
class CredentialAvailabilityResult:
    reference: CredentialReference
    availability: CredentialAvailability

    def __post_init__(self) -> None:
        if not isinstance(self.reference, CredentialReference):
            raise CredentialError("Credential availability requires a credential reference.")
        try:
            object.__setattr__(self, "availability", CredentialAvailability(self.availability))
        except (TypeError, ValueError) as error:
            raise CredentialError("Unsupported credential availability.") from error

    @property
    def is_available(self) -> bool:
        return self.availability is CredentialAvailability.AVAILABLE


class CredentialMaterial:
    """Opaque in-memory value: repr/str deliberately never reveal its contents."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        if not isinstance(value, str) or not value:
            raise CredentialError("Credential material must be a non-empty string.")
        self._value = value

    def reveal(self) -> str:
        """Use only within an injected platform boundary, never presentation code."""
        return self._value

    def __repr__(self) -> str:
        return "<CredentialMaterial redacted>"

    def __str__(self) -> str:
        return "[redacted]"


@dataclass(frozen=True)
class CredentialRetrievalResult:
    reference: CredentialReference
    availability: CredentialAvailability
    material: CredentialMaterial | None = field(default=None, repr=False, compare=False)
    error_code: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.reference, CredentialReference):
            raise CredentialError("Credential result requires a credential reference.")
        try:
            object.__setattr__(self, "availability", CredentialAvailability(self.availability))
        except (TypeError, ValueError) as error:
            raise CredentialError("Unsupported credential availability.") from error
        if self.availability is CredentialAvailability.AVAILABLE:
            if not isinstance(self.material, CredentialMaterial) or self.error_code is not None:
                raise CredentialError("Available credential result requires opaque material only.")
        elif self.material is not None:
            raise CredentialError("Missing credential result must not include material.")
        if self.error_code is not None and (not isinstance(self.error_code, str) or not self.error_code.strip()):
            raise CredentialError("Credential error code must be a non-empty string when provided.")


class CredentialAvailabilityProvider(Protocol):
    def availability(self, reference: CredentialReference) -> CredentialAvailabilityResult: ...


class CredentialRetrievalProvider(Protocol):
    def retrieve(self, reference: CredentialReference) -> CredentialRetrievalResult: ...


class CredentialStorageProvider(Protocol):
    def store(self, reference: CredentialReference, material: CredentialMaterial) -> None: ...


class CredentialRemovalProvider(Protocol):
    def remove(self, reference: CredentialReference) -> bool: ...


class CredentialSnapshotProvider(Protocol):
    """Optional transactional capability used only by deterministic stores."""
    def snapshot(self, reference: CredentialReference) -> CredentialMaterial | None: ...
    def restore(self, reference: CredentialReference, material: CredentialMaterial | None) -> None: ...


class WindowsCredentialBackend(Protocol):
    """Narrow Windows Credential Manager port; tests inject a deterministic fake."""
    def read(self, target: str) -> bytes | None: ...
    def write(self, target: str, value: bytes) -> None: ...
    def delete(self, target: str) -> bool: ...


class NativeWindowsCredentialManagerBackend:
    """Minimal Windows Credential Manager implementation, imported lazily.

    Nothing constructs or calls this backend during normal offline composition
    or tests. It is available only to a future approved onboarding composition.
    """
    _TYPE_GENERIC = 1
    _PERSIST_LOCAL_MACHINE = 2

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise CredentialError("Windows Credential Manager is unavailable on this platform.")
        import ctypes
        from ctypes import wintypes
        self._ctypes, self._wintypes = ctypes, wintypes
        class CREDENTIAL(ctypes.Structure):
            _fields_ = [
                ("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
                ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME),
                ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_byte)),
                ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD), ("Attributes", wintypes.LPVOID),
                ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR),
            ]
        self._credential = CREDENTIAL
        self._advapi = ctypes.WinDLL("Advapi32.dll", use_last_error=True)

    def read(self, target: str) -> bytes | None:
        pointer = self._ctypes.POINTER(self._credential)()
        if not self._advapi.CredReadW(target, self._TYPE_GENERIC, 0, self._ctypes.byref(pointer)):
            if self._ctypes.get_last_error() == 1168: return None  # ERROR_NOT_FOUND
            raise OSError("Windows Credential Manager read failed.")
        try:
            blob = pointer.contents.CredentialBlob
            return self._ctypes.string_at(blob, pointer.contents.CredentialBlobSize)
        finally:
            self._advapi.CredFree(pointer)

    def write(self, target: str, value: bytes) -> None:
        buffer = self._ctypes.create_string_buffer(value)
        credential = self._credential(0, self._TYPE_GENERIC, target, None, self._wintypes.FILETIME(), len(value), self._ctypes.cast(buffer, self._ctypes.POINTER(self._ctypes.c_byte)), self._PERSIST_LOCAL_MACHINE, 0, None, None, "AI Media Studio")
        if not self._advapi.CredWriteW(self._ctypes.byref(credential), 0):
            raise OSError("Windows Credential Manager write failed.")

    def delete(self, target: str) -> bool:
        if self._advapi.CredDeleteW(target, self._TYPE_GENERIC, 0): return True
        if self._ctypes.get_last_error() == 1168: return False
        raise OSError("Windows Credential Manager delete failed.")


class WindowsCredentialManagerProvider:
    """The only production credential backend accepted by Stage 8.

    It persists opaque bytes exclusively through an injected Windows Credential
    Manager port.  Metadata remains a `CredentialReference`; SQLite/settings
    never receive credential material.  Normal composition still supplies the
    unavailable provider until an approved platform onboarding implementation
    injects this provider.
    """
    PREFIX = "ai-media-studio/publishing/"

    def __init__(self, backend: WindowsCredentialBackend | None = None) -> None:
        self._backend = backend

    def _target(self, reference: CredentialReference) -> str:
        return f"{self.PREFIX}{reference.account.platform.value}/{reference.account.account_id}/{reference.credential_id}"

    def availability(self, reference: CredentialReference) -> CredentialAvailabilityResult:
        if self._backend is None or sys.platform != "win32":
            return CredentialAvailabilityResult(reference, CredentialAvailability.UNAVAILABLE)
        try:
            value = self._backend.read(self._target(reference))
            return CredentialAvailabilityResult(reference, CredentialAvailability.MISSING if value is None else CredentialAvailability.AVAILABLE)
        except Exception:
            return CredentialAvailabilityResult(reference, CredentialAvailability.KEY_UNAVAILABLE)

    def retrieve(self, reference: CredentialReference) -> CredentialRetrievalResult:
        availability = self.availability(reference).availability
        if availability is not CredentialAvailability.AVAILABLE:
            return CredentialRetrievalResult(reference, availability, error_code={
                CredentialAvailability.MISSING: "credential_missing",
                CredentialAvailability.UNAVAILABLE: "secure_store_unavailable",
            }.get(availability, "credential_unreadable"))
        try:
            value = self._backend.read(self._target(reference))
            if value is None: return CredentialRetrievalResult(reference, CredentialAvailability.MISSING, error_code="credential_missing")
            return CredentialRetrievalResult(reference, CredentialAvailability.AVAILABLE, CredentialMaterial(value.decode("utf-8")))
        except Exception:
            return CredentialRetrievalResult(reference, CredentialAvailability.CORRUPT, error_code="credential_unreadable")

    def store(self, reference: CredentialReference, material: CredentialMaterial) -> None:
        if self._backend is None or sys.platform != "win32":
            raise CredentialError("Secure credential storage is unavailable. Reconnect after secure storage is configured.")
        try:
            self._backend.write(self._target(reference), material.reveal().encode("utf-8"))
        except Exception as error:
            raise CredentialError("Credential could not be stored in Windows Credential Manager.") from None

    def remove(self, reference: CredentialReference) -> bool:
        if self._backend is None or sys.platform != "win32": return False
        try: return bool(self._backend.delete(self._target(reference)))
        except Exception: return False


class UnavailableCredentialProvider:
    """Safe production default until an approved OS-backed store is supplied.

    It intentionally stores no material and does not fall back to a file,
    database column, environment variable, or plaintext settings document.
    """
    def availability(self, reference: CredentialReference) -> CredentialAvailabilityResult:
        return CredentialAvailabilityResult(reference, CredentialAvailability.UNAVAILABLE)

    def retrieve(self, reference: CredentialReference) -> CredentialRetrievalResult:
        return CredentialRetrievalResult(reference, CredentialAvailability.UNAVAILABLE, error_code="secure_store_unavailable")

    def store(self, reference: CredentialReference, material: CredentialMaterial) -> None:
        raise CredentialError("Secure credential storage is unavailable. Reconnect after secure storage is configured.")

    def remove(self, reference: CredentialReference) -> bool:
        return False


class FakeCredentialProvider:
    """Deterministic in-memory test double; it never accesses an OS store."""

    def __init__(self) -> None:
        self._materials: dict[CredentialReference, CredentialMaterial] = {}

    def availability(self, reference: CredentialReference) -> CredentialAvailabilityResult:
        return CredentialAvailabilityResult(reference, CredentialAvailability.AVAILABLE if reference in self._materials else CredentialAvailability.MISSING)

    def retrieve(self, reference: CredentialReference) -> CredentialRetrievalResult:
        material = self._materials.get(reference)
        if material is None:
            return CredentialRetrievalResult(reference, CredentialAvailability.MISSING, error_code="credential_missing")
        return CredentialRetrievalResult(reference, CredentialAvailability.AVAILABLE, material)

    def store(self, reference: CredentialReference, material: CredentialMaterial) -> None:
        if not isinstance(reference, CredentialReference) or not isinstance(material, CredentialMaterial):
            raise CredentialError("Fake credential provider requires credential reference and opaque material.")
        self._materials[reference] = material

    def remove(self, reference: CredentialReference) -> bool:
        return self._materials.pop(reference, None) is not None

    def snapshot(self, reference: CredentialReference) -> CredentialMaterial | None:
        return self._materials.get(reference)

    def restore(self, reference: CredentialReference, material: CredentialMaterial | None) -> None:
        if material is None:
            self._materials.pop(reference, None)
        else:
            self._materials[reference] = material
