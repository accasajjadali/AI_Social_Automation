import base64
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.application.ai_engine import AiProviderUnavailableError
from app.application.video_frame_sampling import VideoFrameSampler, VideoFrameSamplingError
from app.application.video_vision_analysis import (
    VideoVisionAnalysisError,
    VideoVisionAnalysisService,
    VideoVisionDraft,
)


def test_frame_sampler_uses_bounded_argument_lists_and_removes_temporaries(tmp_path):
    source = tmp_path / "source video.mp4"
    source.write_bytes(b"source")
    calls = []

    def runner(arguments, **kwargs):
        calls.append((arguments, kwargs))
        if arguments[0] == "ffprobe":
            return SimpleNamespace(returncode=0, stdout=json.dumps({"format": {"duration": "70"}}))
        Path(arguments[-1]).write_bytes(b"jpeg")
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

    frames = VideoFrameSampler(runner=runner).sample(source, count=3)

    assert len(frames) == 3
    assert all(base64.b64decode(frame.jpeg_base64) == b"jpeg" for frame in frames)
    assert calls[0][0][:3] == ("ffprobe", "-v", "error")
    assert [call[0][call[0].index("-ss") + 1] for call in calls[1:]] == ["17.500", "35.000", "52.500"]
    assert all(call[1]["shell"] is False and call[1]["timeout"] == 30 for call in calls)
    assert not any(path.name.startswith("ai-media-frames-") for path in tmp_path.iterdir())


def test_frame_sampler_supports_one_representative_middle_frame(tmp_path):
    source = tmp_path / "source.mp4"
    source.write_bytes(b"source")
    calls = []

    def runner(arguments, **kwargs):
        calls.append(arguments)
        if arguments[0] == "ffprobe":
            return SimpleNamespace(returncode=0, stdout=json.dumps({"format": {"duration": "20"}}))
        Path(arguments[-1]).write_bytes(b"jpeg")
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

    frames = VideoFrameSampler(runner=runner).sample(source, count=1)

    assert len(frames) == 1
    assert frames[0].position_ratio == 0.5
    assert calls[1][calls[1].index("-ss") + 1] == "10.000"


def test_frame_sampler_rejects_unavailable_source(tmp_path):
    with pytest.raises(VideoFrameSamplingError, match="unavailable"):
        VideoFrameSampler().sample(tmp_path / "missing.mp4")


class _Sampler:
    def sample(self, source_path, count):
        assert source_path == "video.mp4"
        assert count == 3
        return tuple(SimpleNamespace(jpeg_base64=f"frame-{index}") for index in range(3))


def test_vision_analysis_preserves_safe_frame_sampling_error():
    class FailedSampler:
        def sample(self, source_path, count):
            assert source_path == "video.mp4"
            assert count == 3
            raise VideoFrameSamplingError("A representative video frame could not be extracted.")

    with pytest.raises(VideoVisionAnalysisError, match="representative video frame"):
        VideoVisionAnalysisService(_Engine(), FailedSampler()).analyze(
            "video.mp4", channel_context="youtube channel nature-art-youtube"
        )


class _Engine:
    def __init__(self):
        self.calls = []

    def generate(self, feature, prompt, **kwargs):
        self.calls.append((feature, prompt, kwargs))
        if feature == "video_vision_observation":
            assert "Do not return JSON or metadata" in prompt
            assert kwargs["images"][0].startswith("frame-")
            return SimpleNamespace(text="Hands assemble a lion from leaves.")
        assert feature == "video_vision_metadata"
        assert "Hands assemble a lion from leaves." in prompt
        assert "images" not in kwargs
        assert kwargs["require_json"] is True
        return SimpleNamespace(structured_data={
            "summary": "Hands assemble a lion from leaves.",
            "hook": "Watch loose leaves become a lion.",
            "title": "A Lion Made From Leaves",
            "description": "A nature-art transformation assembled piece by piece.",
            "tags": ["nature art", "leaf art", "lion art", "creative process", "shorts"],
            "hashtags": ["#NatureArt", "#LeafArt", "#Shorts"],
            "edit_guidance": "Open with the finished eye detail, then show the build.",
        })


def test_vision_analysis_returns_reviewable_metadata_without_mutating_source():
    engine = _Engine()
    draft = VideoVisionAnalysisService(engine, _Sampler()).analyze(
        "video.mp4", channel_context="Nature Reveal YouTube", count=3
    )
    assert draft.title == "A Lion Made From Leaves"
    assert draft.hook.startswith("Watch")
    assert draft.tags[-1] == "shorts"
    assert draft.hashtags == ("#NatureArt", "#LeafArt", "#Shorts")
    assert [call[0] for call in engine.calls] == [
        "video_vision_observation", "video_vision_observation",
        "video_vision_observation", "video_vision_timeline",
        "video_vision_metadata"
    ]


def test_vision_analysis_tries_sampled_frames_sequentially_after_blank_frame_errors():
    class FailedFramesEngine:
        def __init__(self):
            self.images = []

        def generate(self, feature, _prompt, **kwargs):
            assert feature == "video_vision_observation"
            self.images.append(kwargs["images"])
            raise AiProviderUnavailableError("Local Ollama returned no observation.")

    engine = FailedFramesEngine()
    with pytest.raises(VideoVisionAnalysisError, match="no observation"):
        VideoVisionAnalysisService(engine, _Sampler()).analyze(
            "video.mp4", channel_context="Nature Reveal YouTube"
        )

    assert engine.images == [("frame-0",), ("frame-1",), ("frame-2",)]


def test_vision_analysis_preserves_bounded_safe_provider_error():
    class FailedEngine:
        def generate(self, *_args, **_kwargs):
            raise AiProviderUnavailableError(
                "Local Ollama rejected the generation request: model runner failed."
            )

    with pytest.raises(VideoVisionAnalysisError, match="model runner failed"):
        VideoVisionAnalysisService(FailedEngine(), _Sampler()).analyze(
            "video.mp4", channel_context="Nature Reveal YouTube", count=3
        )


def test_partial_moondream_metadata_is_completed_from_visual_observation():
    class PartialEngine:
        def __init__(self):
            self.calls = []

        def generate(self, feature, prompt, **kwargs):
            self.calls.append((feature, prompt, kwargs))
            if feature == "video_vision_observation":
                return SimpleNamespace(text="Hands arrange colorful leaves into a lion face.")
            if feature == "video_vision_metadata":
                return SimpleNamespace(structured_data={"title": "Colorful Leaf Lion"})
            if feature == "video_vision_title":
                return SimpleNamespace(text="You Won't Believe This Lion Is Made From Leaves")
            if feature == "video_vision_hook":
                return SimpleNamespace(text="Watch scattered leaves become a detailed lion face.")
            return SimpleNamespace(
                text="leaf art, lion art, nature art, creative process, handmade art, shorts"
            )

    engine = PartialEngine()
    draft = VideoVisionAnalysisService(engine, _Sampler()).analyze(
        "video.mp4", channel_context="Nature Reveal YouTube", count=3
    )

    assert draft.summary == "Hands arrange colorful leaves into a lion face."
    assert draft.title == "You Won't Believe This Lion Is Made From Leaves"
    assert draft.hook == "Watch scattered leaves become a detailed lion face."
    assert len(draft.tags) >= 5
    assert len(draft.hashtags) >= 3
    assert all(item.startswith("#") for item in draft.hashtags)
    assert draft.edit_guidance
    assert [call[0] for call in engine.calls] == [
        "video_vision_observation", "video_vision_observation",
        "video_vision_observation", "video_vision_timeline",
        "video_vision_metadata", "video_vision_title",
        "video_vision_hook", "video_vision_keywords"
    ]
    assert "high-retention short-form social metadata editor" in engine.calls[4][1]
    assert "images" not in engine.calls[5][2]
    assert draft.hashtags[:3] == ("#LeafArt", "#LionArt", "#NatureArt")


def test_incomplete_repair_still_returns_safe_editable_fallback():
    class IncompleteEngine:
        def generate(self, feature, _prompt, **_kwargs):
            if feature == "video_vision_observation":
                return SimpleNamespace(text="Hands arrange flowers into a small car artwork.")
            return SimpleNamespace(structured_data={"title": "A Car Made From Flowers"})

    draft = VideoVisionAnalysisService(IncompleteEngine(), _Sampler()).analyze(
        "video.mp4", channel_context="Nature Reveal YouTube", count=3
    )

    assert draft.title == "A Car Made From Flowers"
    assert draft.summary == "Hands arrange flowers into a small car artwork."
    assert len(draft.tags) >= 5
    assert len(draft.hashtags) >= 3


def test_invalid_structured_json_uses_plain_grounded_suggestions():
    class InvalidJsonEngine:
        def generate(self, feature, _prompt, **_kwargs):
            if feature == "video_vision_observation":
                return SimpleNamespace(text="Hands arrange flowers into a small car artwork.")
            if feature == "video_vision_metadata":
                raise AiProviderUnavailableError(
                    "Local Ollama generation did not complete. Confirm Ollama is running."
                )
            if feature == "video_vision_title":
                return SimpleNamespace(text="A Tiny Car Made Entirely From Flowers")
            if feature == "video_vision_hook":
                return SimpleNamespace(text="Watch loose flowers become a surprisingly detailed car.")
            return SimpleNamespace(
                text="flower art, car art, nature art, miniature art, creative process, shorts"
            )

    draft = VideoVisionAnalysisService(InvalidJsonEngine(), _Sampler()).analyze(
        "video.mp4", channel_context="Nature Reveal YouTube", count=3
    )

    assert draft.title == "A Tiny Car Made Entirely From Flowers"
    assert draft.hook == "Watch loose flowers become a surprisingly detailed car."
    assert draft.tags[0] == "flower art"
    assert draft.hashtags[0] == "#FlowerArt"


def test_missing_text_model_is_reported_instead_of_returning_generic_copy():
    class MissingTextModelEngine:
        def generate(self, feature, _prompt, **_kwargs):
            if feature == "video_vision_observation":
                return SimpleNamespace(text="Hands arrange flowers into a small car artwork.")
            raise AiProviderUnavailableError(
                "Local Ollama rejected the generation request: model qwen2.5:1.5b not found."
            )

    with pytest.raises(VideoVisionAnalysisError, match="qwen2.5:1.5b not found"):
        VideoVisionAnalysisService(MissingTextModelEngine(), _Sampler()).analyze(
            "video.mp4", channel_context="Nature Reveal YouTube", count=3
        )


def test_vision_draft_rejects_unbounded_or_incomplete_metadata():
    with pytest.raises(ValueError):
        VideoVisionDraft.from_mapping({"title": "Only a title"})


def test_vision_analysis_combines_beginning_middle_and_end_before_metadata():
    class TimelineEngine:
        def __init__(self):
            self.observations = iter((
                "A donkey hangs from a crane above the ocean.",
                "A giant sea creature rises toward the suspended donkey.",
                "The creature swallows the donkey and the empty chain remains.",
            ))
            self.metadata_prompt = ""

        def generate(self, feature, prompt, **kwargs):
            if feature == "video_vision_observation":
                return SimpleNamespace(text=next(self.observations))
            if feature == "video_vision_timeline":
                assert len(kwargs["images"]) == 3
                return SimpleNamespace(
                    text="A donkey is suspended as bait before a sea monster swallows it."
                )
            self.metadata_prompt = prompt
            return SimpleNamespace(structured_data={
                "summary": "A suspended donkey is used as bait and swallowed by a sea monster.",
                "hook": "They lowered a donkey as bait—then the monster surfaced.",
                "title": "A Donkey Was Used as Bait for a Sea Monster",
                "description": "A giant creature rises from the ocean and takes the suspended bait.",
                "tags": ["sea monster", "donkey bait", "ocean creature", "monster attack", "short video"],
                "hashtags": ["#SeaMonster", "#MonsterAttack", "#OceanCreature"],
                "edit_guidance": "Preserve the full setup, attack, and empty-chain reveal.",
            })

    engine = TimelineEngine()
    draft = VideoVisionAnalysisService(engine, _Sampler()).analyze(
        "video.mp4",
        channel_context="TikTok Trend Pulse. Content series: Monster Ocean Attack.",
        count=3,
    )

    assert "A donkey is suspended as bait" in engine.metadata_prompt
    assert draft.title == "A Donkey Was Used as Bait for a Sea Monster"
