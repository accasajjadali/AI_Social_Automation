"""Qt-free strict state transitions for persisted publishing queue entries."""
from enum import StrEnum
from app.database.models import PublishingQueueEntry

class PublishingQueueStatus(StrEnum):
    QUEUED="queued"; WAITING_FOR_SCHEDULE="waiting_for_schedule"; PROCESSING="processing"; PUBLISHED="published"; FAILED="failed"; CANCELLED="cancelled"

_TRANSITIONS={
    PublishingQueueStatus.QUEUED:{PublishingQueueStatus.WAITING_FOR_SCHEDULE,PublishingQueueStatus.PROCESSING,PublishingQueueStatus.CANCELLED},
    PublishingQueueStatus.WAITING_FOR_SCHEDULE:{PublishingQueueStatus.PROCESSING,PublishingQueueStatus.CANCELLED},
    PublishingQueueStatus.PROCESSING:{PublishingQueueStatus.PUBLISHED,PublishingQueueStatus.FAILED},
    PublishingQueueStatus.FAILED:{PublishingQueueStatus.QUEUED}, PublishingQueueStatus.PUBLISHED:set(), PublishingQueueStatus.CANCELLED:set(),
}
class PublishingQueueService:
    def __init__(self, repository): self.repository=repository
    def enqueue(self, workspace_id, scheduled_publication_id, entry_id, available_at=None):
        prior=self.repository.find_identity(workspace_id,scheduled_publication_id)
        if prior:return prior
        status=PublishingQueueStatus.WAITING_FOR_SCHEDULE if available_at else PublishingQueueStatus.QUEUED
        return self.repository.create(PublishingQueueEntry(id=entry_id,workspace_id=workspace_id,scheduled_publication_id=scheduled_publication_id,status=status.value,available_at=available_at))
    def transition(self, entry, target, *, generation=None, error_code=None, error_message=None, external_publication_id=None):
        target=PublishingQueueStatus(target); current=PublishingQueueStatus(entry.status)
        if generation is not None and generation != entry.attempt_generation: return entry
        if target is current and target is PublishingQueueStatus.CANCELLED:return entry
        if target not in _TRANSITIONS[current]: raise ValueError(f"Invalid publishing queue transition: {current} -> {target}")
        if target is PublishingQueueStatus.FAILED:
            if not isinstance(error_code, str) or not error_code.strip() or not isinstance(error_message, str) or not error_message.strip():
                raise ValueError("Failed publishing queue entries require safe error details.")
            if "traceback" in error_code.casefold() or "traceback" in error_message.casefold():
                raise ValueError("Publishing queue errors must not contain traceback details.")
        if target is PublishingQueueStatus.PROCESSING: entry.attempt_generation += 1
        if external_publication_id is not None and (not isinstance(external_publication_id, str) or not external_publication_id.strip()):
            raise ValueError("External publication identifier must be safe text.")
        entry.status=target.value; entry.safe_error_code=error_code if target is PublishingQueueStatus.FAILED else None; entry.safe_error_message=error_message if target is PublishingQueueStatus.FAILED else None
        if target is PublishingQueueStatus.PUBLISHED: entry.external_publication_id=external_publication_id
        return self.repository.save(entry)
