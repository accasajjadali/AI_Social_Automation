"""Restart-safe bounded file logging with pre-format secret redaction."""
from __future__ import annotations
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from app.security.redaction import redact

class RedactingFilter(logging.Filter):
    def filter(self, record):
        record.msg=redact(record.getMessage()); record.args=(); return True

def configure_local_logging(directory, *, name="ai_media_studio", max_bytes=262144, backups=3):
    path=Path(directory); path.mkdir(parents=True,exist_ok=True); logger=logging.getLogger(name); logger.setLevel(logging.INFO); logger.propagate=False
    target=(path/f"{name}.log").resolve()
    for handler in logger.handlers:
        if isinstance(handler,RotatingFileHandler) and Path(handler.baseFilename).resolve()==target: return logger
    handler=RotatingFileHandler(target,maxBytes=max_bytes,backupCount=backups,encoding="utf-8"); handler.addFilter(RedactingFilter()); handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s")); logger.addHandler(handler); return logger
