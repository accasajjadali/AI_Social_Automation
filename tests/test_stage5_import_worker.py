from pathlib import Path
from types import SimpleNamespace
from app.application.imports import BatchImportController, ImportStatus
class Importer:
 def import_file(self,path): return SimpleNamespace(duplicate=False,warnings=())
def test_batch_controller_notification_is_framework_neutral_for_worker_adapters():
 events=[]; controller=BatchImportController(Importer(),events.append); state=controller.run([Path("one.mp4")])
 assert state.status is ImportStatus.COMPLETED and events[-1] is state
