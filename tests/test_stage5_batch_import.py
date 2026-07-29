from pathlib import Path
from types import SimpleNamespace
from app.application.imports import BatchImportController, ImportStatus
class Importer:
 def __init__(self):self.calls=[]
 def import_file(self,path):self.calls.append(path);return SimpleNamespace(duplicate=path.name=="old.mp4",warnings=("metadata unavailable",) if path.name=="warn.mp4" else ())
def test_batch_import_translates_results_and_reports_summary():
 states=[]; controller=BatchImportController(Importer(),states.append); final=controller.run([Path("new.mp4"),Path("old.mp4"),Path("warn.mp4")])
 assert final.status is ImportStatus.COMPLETED and final.imported_count==1 and final.duplicate_count==1 and states
def test_batch_import_cancels_between_files():
 importer=Importer(); controller=BatchImportController(importer,lambda state: controller.cancel() if len(importer.calls)==1 else None); final=controller.run([Path("one.mp4"),Path("two.mp4")])
 assert final.status is ImportStatus.CANCELLED and len(importer.calls)==1 and final.items[1].status is ImportStatus.CANCELLED
