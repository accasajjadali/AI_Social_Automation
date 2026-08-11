"""Frozen-safe read-only resource and writable per-user path policy."""
from __future__ import annotations
import os, sys
from pathlib import Path
from app.version import APPLICATION_SLUG

class RuntimePathError(RuntimeError): pass

def application_root(*, executable=None, frozen=None):
    frozen=getattr(sys,"frozen",False) if frozen is None else frozen
    if frozen:
        path=Path(executable or sys.executable).resolve().parent
    else: path=Path(__file__).resolve().parents[1]
    if not path.exists(): raise RuntimePathError("Application resources are unavailable.")
    return path

def resource_path(relative, *, executable=None, frozen=None, bundle_root=None):
    if not isinstance(relative,str) or not relative.strip() or Path(relative).is_absolute() or ".." in Path(relative).parts: raise RuntimePathError("Application resource path is invalid.")
    is_frozen=getattr(sys,"frozen",False) if frozen is None else frozen
    # One-folder PyInstaller keeps collected data below _internal (sys._MEIPASS),
    # while the executable directory remains read-only installation content.
    root = Path(bundle_root or getattr(sys, "_MEIPASS", "")) if is_frozen and (bundle_root or getattr(sys, "_MEIPASS", None)) else application_root(executable=executable,frozen=is_frozen)
    path=root/relative
    if not path.is_file(): raise RuntimePathError("Application resource is unavailable.")
    return path

def user_data_root(*, local_app_data=None):
    base=Path(local_app_data or os.environ.get("LOCALAPPDATA") or Path.home()/"AppData"/"Local")
    path=base/APPLICATION_SLUG
    path.mkdir(parents=True,exist_ok=True)
    return path

def user_paths(*, local_app_data=None):
    root=user_data_root(local_app_data=local_app_data)
    return {"root":root,"database":root/"data"/"application.sqlite3","logs":root/"logs","backups":root/"backups","settings":root/"desktop-settings.json"}
