from pathlib import Path
from app.config import load_settings


def test_default_yaml_loads_from_project_root():
    settings = load_settings(root=Path("D:/AI_Social_Automation"))
    assert settings.workspace_storage_root == Path("D:/AI_Social_Automation/content/workspaces")
    assert ".mp4" in settings.supported_video_extensions
    assert settings.content_root == Path("D:/AI_Social_Automation/content")
    assert settings.database_url.endswith("/data/social_automation.db")
    assert settings.ai.ollama_model == "moondream:latest"
    assert settings.ai.ollama_timeout_seconds == 600
