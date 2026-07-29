from pathlib import Path
import pytest
from app.application.imports import BatchImportState, ImportItemState, ImportStatus, ImportSummaryCategory, summarize_import
def state(*statuses,cancelled=False):return BatchImportState(tuple(ImportItemState(Path(f"{i}.mp4"),status,"detail" if status in {ImportStatus.WARNING,ImportStatus.FAILED} else "") for i,status in enumerate(statuses)),ImportStatus.CANCELLED if cancelled else ImportStatus.COMPLETED,cancelled)
@pytest.mark.parametrize(("value","category","refresh"),[
 (state(ImportStatus.IMPORTED),ImportSummaryCategory.IMPORTED,True),(state(ImportStatus.DUPLICATE),ImportSummaryCategory.DUPLICATES,False),(state(ImportStatus.WARNING),ImportSummaryCategory.WARNINGS,True),(state(ImportStatus.IMPORTED,ImportStatus.FAILED),ImportSummaryCategory.PARTIAL_FAILURE,True),(state(ImportStatus.FAILED),ImportSummaryCategory.FAILED,False),(state(ImportStatus.IMPORTED,ImportStatus.CANCELLED,cancelled=True),ImportSummaryCategory.CANCELLED,True),(state(ImportStatus.CANCELLED,cancelled=True),ImportSummaryCategory.CANCELLED,False)])
def test_import_summary_categories_and_refresh_decisions(value,category,refresh):
 summary=summarize_import(value);assert summary.category is category and summary.refresh_library is refresh
