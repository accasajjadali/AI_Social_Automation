"""YAML-backed, Pydantic-checked settings."""
from pathlib import Path
import sys
import yaml
from pydantic import BaseModel, Field, field_validator
from app.runtime_paths import resource_path, user_data_root


class AppSettings(BaseModel):
    application_name: str
    database_url: str
    content_root: Path
    data_root: Path
    logs_root: Path
    workspace_storage_root: Path
    session_file: Path
    supported_platforms: list[str] = Field(min_length=1)
    supported_video_extensions: list[str] = Field(min_length=1)
    default_lifecycle_folders: list[str] = Field(min_length=1)
    manifest_version: int = Field(ge=1)
    queue: "QueueSettings"
    scheduler: "SchedulerSettings"
    ai: "AiSettings" = Field(default_factory=lambda: AiSettings())
    youtube_oauth_callback_port: int = Field(default=8765, ge=1, le=65535)
    meta_oauth_callback_port: int = Field(default=8766, ge=1, le=65535)
    tiktok_oauth_callback_port: int = Field(default=8767, ge=1, le=65535)
    credential_key_path: Path
    youtube_oauth_scopes: list[str] = Field(min_length=1)
    youtube_upload_chunk_size: int = Field(default=8388608, gt=0)
    youtube_upload_max_attempts: int = Field(default=3, ge=1)
    youtube_upload_backoff_base_seconds: int = Field(default=5, gt=0)
    youtube_upload_backoff_max_seconds: int = Field(default=60, gt=0)
    youtube_default_privacy_status: str = "private"
    youtube_default_category_id: str = "22"
    youtube_upload_progress_step: int = Field(default=10, ge=1, le=100)
    youtube_upload_interrupted_after_minutes: int = Field(default=60, ge=1)

    @field_validator("supported_platforms", "supported_video_extensions", "default_lifecycle_folders")
    @classmethod
    def unique_values(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)) or any(not item.strip() for item in values):
            raise ValueError("Values must be unique, non-empty strings.")
        return values


def load_settings(path: Path | None = None, root: Path | None = None) -> AppSettings:
    project_root = root or (user_data_root() if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2])
    source = path or resource_path("app/config/default.yaml")
    data = yaml.safe_load(source.read_text(encoding="utf-8"))
    settings = AppSettings.model_validate(data)
    return settings.model_copy(update={
        "content_root": project_root / settings.content_root,
        "workspace_storage_root": project_root / settings.workspace_storage_root,
        "data_root": project_root / settings.data_root,
        "logs_root": project_root / settings.logs_root,
        "session_file": project_root / settings.session_file,
        "credential_key_path": project_root / settings.credential_key_path,
        "database_url": settings.database_url.replace("sqlite:///data/", f"sqlite:///{project_root.as_posix()}/data/"),
    })


class QueueSettings(BaseModel):
    default_priority: str = "normal"
    default_max_attempts: int = Field(default=3, ge=1)
    polling_interval_seconds: float = Field(default=2, gt=0)
    retry_base_delay_seconds: int = Field(default=30, gt=0)
    retry_max_delay_seconds: int = Field(default=3600, gt=0)
    stale_job_timeout_seconds: int = Field(default=900, gt=0)
    worker_batch_size: int = Field(default=10, ge=1)

class SchedulerSettings(BaseModel):
    scheduler_poll_interval_seconds: float = Field(default=30, gt=0)
    scheduler_batch_size: int = Field(default=25, ge=1)
    scheduler_stale_run_timeout_seconds: int = Field(default=900, gt=0)

class AiSettings(BaseModel):
    """Secret-free local selection defaults for the provider abstraction."""
    default_provider: str | None = "mock"
    feature_provider_overrides: dict[str, str] = Field(default_factory=dict)
    temperature: float = Field(default=0.2, ge=0, le=2)
    max_tokens: int = Field(default=1024, ge=1)
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3-vl:8b-instruct"
    ollama_text_model: str = "qwen3-vl:8b-instruct"
    ollama_timeout_seconds: float = Field(default=600, gt=0, le=600)
