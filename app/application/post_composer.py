"""Qt-free controller for an immutable local publishing draft."""
from dataclasses import dataclass
from typing import Callable, Mapping

from app.application.lifecycle import FriendlyErrorReporter
from app.domain.publishing import Caption, Hashtag, Hashtags, PostDraft, PublishingPlatform, SelectedMediaReference, SelectedPlatforms


@dataclass(frozen=True)
class PostComposerPresentationState:
    draft: PostDraft | None = None
    saved_draft: PostDraft | None = None
    message: str = ""
    is_dirty: bool = False
    is_disposed: bool = False


class PostComposerController:
    """Builds and saves immutable drafts through injected local boundaries only."""
    def __init__(self, *, validators: Mapping[PublishingPlatform, Callable[[PostDraft], None]] = (), save_draft=None, errors=None):
        self._validators, self._save, self._errors = dict(validators), save_draft, errors or FriendlyErrorReporter()
        self._state = PostComposerPresentationState(); self._disposed = False
    @property
    def state(self): return self._state
    def edit(self, media, caption="", hashtags=(), platforms=()):
        if self._disposed: return self._failure("Could not edit draft", "Composer is unavailable.")
        try:
            draft = PostDraft(SelectedMediaReference(*media) if isinstance(media, tuple) else media, Caption(caption), Hashtags(tuple(Hashtag(tag) if isinstance(tag, str) else tag for tag in hashtags)), SelectedPlatforms(tuple(PublishingPlatform.parse(p) for p in platforms)))
            for platform in draft.platforms.values:
                if platform in self._validators: self._validators[platform](draft)
            self._state = PostComposerPresentationState(draft, self._state.saved_draft, "", draft != self._state.saved_draft)
        except Exception as error: self._state = PostComposerPresentationState(self._state.draft, self._state.saved_draft, self._errors.report("Could not edit draft", error).message, self._state.is_dirty)
        return self._state
    def save(self):
        if self._disposed or self._state.draft is None: return self._failure("Could not save draft", "A draft is required.")
        try:
            if self._save is not None: self._save(self._state.draft)
            self._state = PostComposerPresentationState(self._state.draft, self._state.draft, "Draft saved.")
        except Exception as error: self._state = PostComposerPresentationState(self._state.draft, self._state.saved_draft, self._errors.report("Could not save draft", error).message, self._state.is_dirty)
        return self._state
    def cancel(self):
        self._state = PostComposerPresentationState(self._state.saved_draft, self._state.saved_draft); return self._state
    def reset(self):
        self._state = PostComposerPresentationState(saved_draft=self._state.saved_draft); return self._state
    def dispose(self): self._disposed=True; self._state=PostComposerPresentationState(self._state.draft,self._state.saved_draft,self._state.message,self._state.is_dirty,True)
    def _failure(self, context, message):
        self._state=PostComposerPresentationState(self._state.draft,self._state.saved_draft,self._errors.report(context,ValueError(message)).message,self._state.is_dirty,self._disposed); return self._state
