"""YouTube Shorts versus long-form classification and explicit routing."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.media.probes import MediaMetadata


class YouTubeFormat(StrEnum):
    SHORT = "short"
    LONG_FORM = "long_form"
    UNKNOWN = "unknown"


class YouTubeFormatPreference(StrEnum):
    AUTO = "auto"
    SHORT = "short"
    LONG_FORM = "long_form"


@dataclass(frozen=True)
class YouTubeFormatDecision:
    predicted_format: YouTubeFormat
    selected_format: YouTubeFormat
    reason: str
    requires_review: bool = False
    content_id_warning: str | None = None


def classify_youtube_format(
    metadata: MediaMetadata,
    *,
    preference: YouTubeFormatPreference | str = YouTubeFormatPreference.AUTO,
    active_content_id_claim: bool = False,
) -> YouTubeFormatDecision:
    """Classify using YouTube's current square/vertical, <=3 minute rule.

    YouTube makes the final server-side classification. An explicit preference
    controls routing and validation, but cannot force YouTube to contradict the
    media's actual dimensions and duration.
    """

    preference = YouTubeFormatPreference(preference)
    width, height, duration = metadata.width, metadata.height, metadata.duration_seconds
    known = (
        isinstance(width, int)
        and not isinstance(width, bool)
        and width > 0
        and isinstance(height, int)
        and not isinstance(height, bool)
        and height > 0
        and isinstance(duration, (int, float))
        and not isinstance(duration, bool)
        and 0 < duration
    )
    if not known:
        predicted = YouTubeFormat.UNKNOWN
        reason = "Duration and dimensions must be verified before YouTube routing."
    elif width <= height and duration <= 180:
        predicted = YouTubeFormat.SHORT
        reason = "Square or vertical media up to three minutes is expected to be classified as a Short."
    else:
        predicted = YouTubeFormat.LONG_FORM
        reason = "Wide media or media longer than three minutes is expected to be long-form."

    selected = predicted if preference is YouTubeFormatPreference.AUTO else YouTubeFormat(preference.value)
    mismatch = predicted is not YouTubeFormat.UNKNOWN and selected is not predicted
    requires_review = predicted is YouTubeFormat.UNKNOWN or mismatch
    if mismatch:
        reason = (
            f"The selected {selected.value.replace('_', '-')} route conflicts with "
            f"the media properties, which predict {predicted.value.replace('_', '-')}."
        )

    claim_warning = None
    if (
        selected is YouTubeFormat.SHORT
        and isinstance(duration, (int, float))
        and not isinstance(duration, bool)
        and duration > 60
        and active_content_id_claim
    ):
        claim_warning = (
            "A Short longer than one minute with an active Content ID claim may "
            "be blocked globally by YouTube."
        )
        requires_review = True

    return YouTubeFormatDecision(predicted, selected, reason, requires_review, claim_warning)
