import pytest

from app.application.moment_analysis import ClipProposal
from app.application.short_form_edit_plans import (
    CropStrategy,
    ShortFormEditOptions,
    ShortFormEditPlanBuilder,
    SubtitleDelivery,
)
from app.database.models import MediaAsset


def _proposal():
    return ClipProposal("proposal", 12.25, 72.25, 2.0, (("signal", 1.0),), ("Clear spoken idea.",),
                        "A useful excerpt", "Open with this useful idea", (), 1)


def _asset(workspace="workspace"):
    return MediaAsset(id="asset", workspace_id=workspace, media_type="video", source_path="D:/source.mp4",
                      canonical_path="D:/source.mp4", filename="source.mp4", extension=".mp4",
                      file_size_bytes=1, content_hash="source-hash")


def test_builds_exact_rational_non_destructive_edit_plan_with_provenance():
    builder = ShortFormEditPlanBuilder()
    options = ShortFormEditOptions("youtube_shorts", CropStrategy.FILL_CENTER, SubtitleDelivery.SIDECAR)
    plan = builder.build(workspace_id="workspace", mapping_id="mapping", source_file_id="source",
                         source_fingerprint="fingerprint", proposal=_proposal(), media_asset=_asset(), options=options)
    clip = plan.project.timeline.tracks[0].clips[0]
    assert str(clip.source_in.seconds) == "49/4"
    assert str(clip.source_out.seconds) == "289/4"
    assert str(plan.project.timeline.duration.seconds) == "60"
    assert plan.preset.name == "YouTube Shorts" and plan.hook_text == "Open with this useful idea"
    assert plan.mapping_id == "mapping" and plan.source_fingerprint == "fingerprint"


def test_plan_is_deterministic_editable_and_validates_scope_and_options():
    builder = ShortFormEditPlanBuilder()
    options = ShortFormEditOptions("tiktok", CropStrategy.MANUAL, SubtitleDelivery.BURN_IN, False)
    first = builder.build(workspace_id="workspace", mapping_id="mapping", source_file_id="source", source_fingerprint="fingerprint", proposal=_proposal(), media_asset=_asset(), options=options)
    second = builder.build(workspace_id="workspace", mapping_id="mapping", source_file_id="source", source_fingerprint="fingerprint", proposal=_proposal(), media_asset=_asset(), options=options)
    assert first.project.id == second.project.id and first.hook_text is None
    with pytest.raises(ValueError, match="supported output"):
        ShortFormEditOptions("unsupported")
    with pytest.raises(ValueError, match="workspace"):
        builder.build(workspace_id="workspace", mapping_id="mapping", source_file_id="source", source_fingerprint="fingerprint", proposal=_proposal(), media_asset=_asset("other"), options=options)
