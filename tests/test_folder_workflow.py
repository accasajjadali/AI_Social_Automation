from uuid import uuid4

from app.application.folder_routing import FolderAccountMapping, MappingSourceFile, SourceFolder
from app.application.folder_workflow import FolderWorkflowController
from app.database.models import SocialAccount, User, Workspace
from app.database.session import create_database, create_session_factory
from app.domain.publishing import PublishingPlatform
from app.repositories.folder_routing import FolderRoutingRepository


class _Scanner:
    def __init__(self): self.calls = []
    def scan_mapping(self, workspace_id, mapping_id): self.calls.append((workspace_id, mapping_id)); return object()


def _controller(tmp_path):
    url = f"sqlite:///{(tmp_path / 'workflow.sqlite3').as_posix()}"; create_database(url); sessions = create_session_factory(url)
    with sessions.begin() as session:
        session.add(User(id="user", username="user", email="user@example.test", password_hash="x")); session.add(Workspace(id="workspace", name="W", slug="w", owner_user_id="user")); session.add_all((SocialAccount(id="a", workspace_id="workspace", platform="youtube", account_name="A", display_name="A", account_identifier="channel-a"), SocialAccount(id="b", workspace_id="workspace", platform="youtube", account_name="B", display_name="B", account_identifier="channel-b")))
    repo = FolderRoutingRepository(sessions); scanner = _Scanner()
    for identifier, account, identity in (("map-a", "a", "channel-a"), ("map-b", "b", "channel-b")):
        repo.create_folder(SourceFolder(f"folder-{identifier}", "workspace", str(tmp_path / identifier), identifier))
        repo.create_mapping(FolderAccountMapping(identifier, "workspace", f"folder-{identifier}", account, PublishingPlatform.YOUTUBE, identity))
    repo.get_or_create_source_file(MappingSourceFile("source-a", "workspace", "map-a", "fingerprint", str(tmp_path / "a.mp4")))
    repo.get_or_create_source_file(MappingSourceFile("source-b", "workspace", "map-b", "fingerprint", str(tmp_path / "b.mp4")))
    return FolderWorkflowController(repo, scanner, "workspace"), repo, scanner


def test_workflow_is_mapping_isolated_and_repeated_start_is_idempotent(tmp_path):
    controller, repo, scanner = _controller(tmp_path)
    assert [item.source_file_id for item in controller.refresh("map-a")] == ["source-a"]
    controller.scan("map-a"); assert scanner.calls == [("workspace", "map-a")]
    first = controller.start("map-a", "source-a"); second = controller.start("map-a", "source-a")
    assert first.id == second.id
    assert repo.list_source_files("workspace", "map-b")[0].state.value == "discovered"


def test_pause_blocks_new_work_and_resume_preserves_mapping_identity(tmp_path):
    controller, _repo, _scanner = _controller(tmp_path)
    controller.pause("map-a")
    try: controller.start("map-a", "source-a")
    except ValueError as error: assert "paused" in str(error)
    else: raise AssertionError("paused mapping accepted work")
    assert controller.resume("map-a").id == "map-a"
