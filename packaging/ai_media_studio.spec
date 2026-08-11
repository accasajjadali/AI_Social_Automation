# PyInstaller one-folder, no-console distribution. Build from repository root.
from PyInstaller.utils.hooks import collect_data_files
from pathlib import Path
from app.version import APPLICATION_NAME, APPLICATION_SLUG

ROOT = Path(SPECPATH).parent
datas = collect_data_files("app", include_py_files=False)
a = Analysis([str(ROOT / "app" / "gui" / "desktop_entry.py")], pathex=[str(ROOT)], binaries=[], datas=datas, hiddenimports=["PySide6", "sqlalchemy.dialects.sqlite", "zoneinfo"], excludes=["tests", "pytest", "__pycache__"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=APPLICATION_SLUG, console=False, debug=False)
coll = COLLECT(exe, a.binaries, a.datas, a.zipfiles, name=APPLICATION_NAME)
