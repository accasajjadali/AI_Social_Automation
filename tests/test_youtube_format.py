import pytest

from app.application.youtube_format import (
    YouTubeFormat,
    YouTubeFormatPreference,
    classify_youtube_format,
)
from app.media.probes import MediaMetadata


@pytest.mark.parametrize(
    "width,height,duration,expected",
    [
        (1080, 1920, 45, YouTubeFormat.SHORT),
        (1080, 1920, 180, YouTubeFormat.SHORT),
        (1080, 1080, 180, YouTubeFormat.SHORT),
        (1920, 1080, 45, YouTubeFormat.LONG_FORM),
        (1080, 1920, 180.01, YouTubeFormat.LONG_FORM),
    ],
)
def test_current_youtube_format_rules(width, height, duration, expected):
    result = classify_youtube_format(
        MediaMetadata(width=width, height=height, duration_seconds=duration)
    )
    assert result.predicted_format is expected
    assert result.selected_format is expected
    assert not result.requires_review


def test_unverified_probe_never_guesses():
    result = classify_youtube_format(MediaMetadata(width=1080, height=1920))
    assert result.predicted_format is YouTubeFormat.UNKNOWN
    assert result.selected_format is YouTubeFormat.UNKNOWN
    assert result.requires_review


def test_explicit_conflicting_route_requires_review():
    result = classify_youtube_format(
        MediaMetadata(width=1920, height=1080, duration_seconds=30),
        preference=YouTubeFormatPreference.SHORT,
    )
    assert result.predicted_format is YouTubeFormat.LONG_FORM
    assert result.selected_format is YouTubeFormat.SHORT
    assert result.requires_review
    assert "conflicts" in result.reason


def test_long_short_with_content_id_claim_warns_and_blocks_automatic_route():
    result = classify_youtube_format(
        MediaMetadata(width=1080, height=1920, duration_seconds=120),
        active_content_id_claim=True,
    )
    assert result.selected_format is YouTubeFormat.SHORT
    assert result.requires_review
    assert "blocked globally" in result.content_id_warning


def test_claim_warning_does_not_apply_to_short_under_one_minute_or_long_form():
    under_minute = classify_youtube_format(
        MediaMetadata(width=1080, height=1920, duration_seconds=60),
        active_content_id_claim=True,
    )
    long_form = classify_youtube_format(
        MediaMetadata(width=1920, height=1080, duration_seconds=120),
        active_content_id_claim=True,
    )
    assert under_minute.content_id_warning is None
    assert long_form.content_id_warning is None
