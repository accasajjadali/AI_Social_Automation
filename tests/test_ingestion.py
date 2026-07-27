from pathlib import Path
import pytest
from types import SimpleNamespace
from app.content.ingestion import ContentIngestor
from app.domain.models import ContentAsset


def test_project_scoped_ready_scan_rejects_only_same_project_duplicates(tmp_path: Path):
    records=[]
    class Assets:
        def find_by_sha256(self,digest,project_id): return next((item for item in records if item.sha256==digest and item.project_id==project_id),None)
        def add(self,item): records.append(item)
    class Manifests:
        def write(self,item): return tmp_path / f"{item.id}.json"
    class Audit:
        def record(self,*args,**kwargs): pass
    workspace=SimpleNamespace(id="w1",slug="workspace")
    project=SimpleNamespace(id="p1",slug="project")
    ready=tmp_path / "workspace" / "projects" / "project" / "READY"; ready.mkdir(parents=True)
    source = ready / "nature.mp4"; source.write_bytes(b"forest")
    ingestor=ContentIngestor(Assets(),Manifests(),Audit(),tmp_path,[".mp4"])
    asset = ingestor.ingest_ready(source, workspace, project)
    assert asset.workspace_id == "w1"
    with pytest.raises(ValueError, match="Duplicate"):
        ingestor.ingest_ready(source, workspace, project)
