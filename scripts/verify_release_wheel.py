"""Fail a release when a wheel contains operational data or secret material."""
from __future__ import annotations

from pathlib import Path, PurePosixPath
import sys
from zipfile import ZipFile


_FORBIDDEN_ROOTS = frozenset({
    "data",
    "logs",
    "content",
    "backups",
    "diagnostics",
    "build",
    "dist",
    ".venv",
    ".ai-supervisor",
})
_FORBIDDEN_SUFFIXES = frozenset({
    ".db",
    ".sqlite",
    ".sqlite3",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".mp4",
    ".mov",
    ".mkv",
    ".avi",
    ".webm",
    ".wav",
    ".mp3",
})
_SECRET_JSON_PREFIXES = ("credential", "client_secret", "token")


def forbidden_members(wheel: Path) -> tuple[str, ...]:
    with ZipFile(wheel) as archive:
        members = archive.namelist()
    rejected: list[str] = []
    for member in members:
        path = PurePosixPath(member)
        parts = tuple(part.casefold() for part in path.parts)
        name = path.name.casefold()
        suffix = path.suffix.casefold()
        root = parts[0] if parts else ""
        is_secret_json = suffix == ".json" and name.startswith(_SECRET_JSON_PREFIXES)
        if (
            root in _FORBIDDEN_ROOTS
            or suffix in _FORBIDDEN_SUFFIXES
            or name in {".env", "local-session.json"}
            or is_secret_json
        ):
            rejected.append(member)
    return tuple(rejected)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: verify_release_wheel.py <wheel>")
        return 2
    wheel = Path(sys.argv[1])
    if not wheel.is_file():
        print("wheel was not created")
        return 2
    rejected = forbidden_members(wheel)
    if rejected:
        print("forbidden release members:")
        print("\n".join(rejected))
        return 1
    print(f"PACKAGE_SAFE: {wheel.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
