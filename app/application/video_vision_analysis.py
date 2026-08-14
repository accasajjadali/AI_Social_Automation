"""Structured local visual analysis for review before editing or scheduling."""
from __future__ import annotations

from dataclasses import dataclass


class VideoVisionAnalysisError(ValueError):
    """Safe local vision-analysis failure."""


@dataclass(frozen=True)
class VideoVisionDraft:
    summary: str
    hook: str
    title: str
    description: str
    tags: tuple[str, ...]
    hashtags: tuple[str, ...]
    edit_guidance: str

    @classmethod
    def from_mapping(cls, value) -> "VideoVisionDraft":
        if not isinstance(value, dict):
            raise VideoVisionAnalysisError("Local visual analysis returned an invalid draft.")
        text_fields = ("summary", "hook", "title", "description", "edit_guidance")
        if any(not isinstance(value.get(field), str) or not value[field].strip() for field in text_fields):
            raise VideoVisionAnalysisError("Local visual analysis returned an incomplete draft.")
        lists = []
        for field, maximum in (("tags", 15), ("hashtags", 8)):
            items = value.get(field)
            if not isinstance(items, list) or not items or len(items) > maximum:
                raise VideoVisionAnalysisError("Local visual analysis returned invalid metadata.")
            normalized = tuple(item.strip() for item in items if isinstance(item, str) and item.strip())
            if len(normalized) != len(items):
                raise VideoVisionAnalysisError("Local visual analysis returned invalid metadata.")
            lists.append(normalized)
        return cls(*(value[field].strip() for field in text_fields[:4]), lists[0], lists[1],
                   value["edit_guidance"].strip())


class VideoVisionAnalysisService:
    def __init__(self, engine, sampler) -> None:
        self._engine, self._sampler = engine, sampler

    def analyze(self, source_path, *, channel_context: str, count: int = 1) -> VideoVisionDraft:
        if not isinstance(channel_context, str) or not channel_context.strip():
            raise VideoVisionAnalysisError("Channel context is required for visual analysis.")
        frames = self._sampler.sample(source_path, count=count)
        prompt = (
            "Analyze this representative middle frame from one nature-art social video. "
            "Return only a JSON object with exactly these keys: summary, hook, title, "
            "description, tags, hashtags, edit_guidance. summary, hook, title, description, "
            "and edit_guidance must be non-empty strings. tags must be an array of 5 to 15 "
            "plain search tags. hashtags must be an array of 3 to 8 strings beginning with #. "
            "Describe only visible evidence; do not invent speech, people, materials, animals, "
            "or outcomes not supported by the frames. The hook and edit guidance are proposals "
            "for user review, not instructions to modify the source file. "
            f"Channel context: {channel_context.strip()}"
        )
        try:
            response = self._engine.generate(
                "video_vision_metadata",
                prompt,
                require_json=True,
                images=tuple(frame.jpeg_base64 for frame in frames),
                temperature=0.1,
                max_tokens=600,
            )
            return VideoVisionDraft.from_mapping(dict(response.structured_data or {}))
        except VideoVisionAnalysisError:
            raise
        except Exception as error:
            raise VideoVisionAnalysisError(
                "Local Ollama video analysis did not complete. Keep Ollama running and retry."
            ) from error
