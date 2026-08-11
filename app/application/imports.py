"""Framework-neutral sequential batch orchestration for MediaImportService."""
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Callable

class ImportStatus(StrEnum):
    IDLE="idle"; QUEUED="queued"; IMPORTING="importing"; IMPORTED="imported"; DUPLICATE="duplicate"; WARNING="warning"; FAILED="failed"; CANCELLED="cancelled"; COMPLETED="completed"
@dataclass(frozen=True)
class ImportItemState:
    path:Path; status:ImportStatus=ImportStatus.QUEUED; message:str=""
@dataclass(frozen=True)
class BatchImportState:
    items:tuple[ImportItemState,...]=(); status:ImportStatus=ImportStatus.IDLE; cancellation_requested:bool=False
    @property
    def total_files(self): return len(self.items)
    @property
    def completed_count(self): return sum(item.status in {ImportStatus.IMPORTED,ImportStatus.DUPLICATE,ImportStatus.WARNING,ImportStatus.FAILED} for item in self.items)
    @property
    def imported_count(self): return sum(item.status is ImportStatus.IMPORTED for item in self.items)
    @property
    def duplicate_count(self): return sum(item.status is ImportStatus.DUPLICATE for item in self.items)
    @property
    def failed_count(self): return sum(item.status is ImportStatus.FAILED for item in self.items)
    @property
    def warning_count(self): return sum(item.status is ImportStatus.WARNING for item in self.items)

class ImportSummaryCategory(StrEnum):
    IMPORTED="imported"; DUPLICATES="duplicates"; WARNINGS="warnings"; PARTIAL_FAILURE="partial_failure"; CANCELLED="cancelled"; FAILED="failed"; EMPTY="empty"
@dataclass(frozen=True)
class ImportSummary:
    category:ImportSummaryCategory; message:str; state:BatchImportState; refresh_library:bool; details:tuple[str,...]=()
def summarize_import(state:BatchImportState)->ImportSummary:
    details=tuple(f"{item.path.name}: {item.message}" for item in state.items if item.message)
    refresh=state.imported_count>0 or state.warning_count>0
    if state.total_files==0:return ImportSummary(ImportSummaryCategory.EMPTY,"No files selected.",state,False)
    if state.cancellation_requested:
        message="Import cancelled after partial completion." if state.completed_count else "Import cancelled."
        return ImportSummary(ImportSummaryCategory.CANCELLED,message,state,refresh,details)
    if state.failed_count and refresh:return ImportSummary(ImportSummaryCategory.PARTIAL_FAILURE,"Import completed with some failures.",state,True,details)
    if state.failed_count:return ImportSummary(ImportSummaryCategory.FAILED,"Import failed.",state,False,details)
    if state.warning_count:return ImportSummary(ImportSummaryCategory.WARNINGS,"Import completed with warnings.",state,True,details)
    if state.duplicate_count and not state.imported_count:return ImportSummary(ImportSummaryCategory.DUPLICATES,"All selected files were already imported.",state,False,details)
    return ImportSummary(ImportSummaryCategory.IMPORTED,"Import completed successfully.",state,True,details)
class BatchImportController:
    def __init__(self, importer, notify:Callable[[BatchImportState],None]|None=None): self.importer=importer;self.notify=notify;self.state=BatchImportState()
    def cancel(self): self.state=BatchImportState(self.state.items,self.state.status,True)
    def run(self, sources):
        self.state=BatchImportState(tuple(ImportItemState(Path(source)) for source in sources),ImportStatus.IMPORTING);self._notify()
        items=list(self.state.items)
        for index,item in enumerate(items):
            if self.state.cancellation_requested:
                items[index:]=[ImportItemState(p.path,ImportStatus.CANCELLED,"Cancelled") for p in items[index:]];break
            try:
                result=self.importer.import_file(item.path)
                status=ImportStatus.DUPLICATE if result.duplicate else (ImportStatus.WARNING if result.warnings else ImportStatus.IMPORTED)
                items[index]=ImportItemState(item.path,status,"; ".join(result.warnings))
            except Exception as exc:
                items[index]=ImportItemState(item.path,ImportStatus.FAILED,str(exc))
            self.state=BatchImportState(tuple(items),ImportStatus.IMPORTING,self.state.cancellation_requested);self._notify()
        final=ImportStatus.CANCELLED if self.state.cancellation_requested else ImportStatus.COMPLETED
        self.state=BatchImportState(tuple(items),final,self.state.cancellation_requested);self._notify();return self.state
    def _notify(self):
        if self.notify:self.notify(self.state)
