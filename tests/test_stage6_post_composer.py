from app.application.post_composer import PostComposerController
from app.domain.publishing import PublishingPlatform


def test_edit_builds_immutable_validated_draft_and_sorts_platforms():
    controller = PostComposerController()
    state = controller.edit(("media-1", "video.mp4"), "hello", ("tag",), ("youtube", "facebook"))
    assert state.draft.caption.text == "hello"
    assert state.draft.platforms.to_persisted() == ("facebook", "youtube")
    assert state.is_dirty


def test_platform_validator_failure_preserves_prior_draft_and_is_friendly():
    def reject(draft): raise ValueError("caption is unsupported")
    controller = PostComposerController(validators={PublishingPlatform.YOUTUBE: reject})
    prior = controller.edit(("media-1", "video.mp4"), "ok", (), ("facebook",)).draft
    state = controller.edit(("media-2", "video.mp4"), "bad", (), ("youtube",))
    assert state.draft == prior
    assert "Could not edit draft" in state.message


def test_save_cancel_and_reset_use_only_injected_local_callback():
    saved=[]; controller=PostComposerController(save_draft=saved.append)
    controller.edit(("media-1", "video.mp4"), "caption", (), ("youtube",))
    assert controller.save().message == "Draft saved."
    assert len(saved) == 1
    controller.edit(("media-2", "other.mp4"), "changed", (), ("youtube",))
    assert controller.cancel().draft == saved[0]
    assert controller.reset().draft is None


def test_disposal_blocks_mutation():
    controller=PostComposerController(); controller.dispose()
    assert controller.edit(("media-1", "video.mp4"), "", (), ("youtube",)).is_disposed
