"""Small, dependency-free runtime compatibility boundary."""

from __future__ import annotations

import sys
from typing import Sequence


MINIMUM_PYTHON = (3, 11)
MAXIMUM_PYTHON_EXCLUSIVE = (3, 15)


class RuntimeCompatibilityError(RuntimeError):
    """A safe startup failure for an unsupported Python runtime."""


def validate_python_runtime(version: Sequence[int] = sys.version_info) -> None:
    """Accept only the documented CPython 3.11 through 3.14 range."""
    actual = tuple(version[:2])
    if actual < MINIMUM_PYTHON or actual >= MAXIMUM_PYTHON_EXCLUSIVE:
        raise RuntimeCompatibilityError(
            "Unsupported Python runtime. Install CPython 3.11 through 3.14 and try again."
        )
