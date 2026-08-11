from app.database.session import create_database,create_session_factory
from app.repositories.publish_projects import PublishProjectRepository
def test_publish_project_repository(tmp_path):
 url=f"sqlite:///{tmp_path/'projects.sqlite3'}";create_database(url);r=PublishProjectRepository(create_session_factory(url));one=r.create("workspace","media.mp4","Title","Description")
 assert r.get_by_id("workspace",one.id).title=="Title" and r.get_by_id("other",one.id) is None
 assert r.list_for_workspace("workspace")[0].id==one.id and one.created_at and one.updated_at
 assert r.update_status("workspace",one.id,"queued").status=="queued"

def test_publish_project_transaction_create_rolls_back(tmp_path):
 url=f"sqlite:///{tmp_path/'transaction.sqlite3'}";create_database(url);sessions=create_session_factory(url);r=PublishProjectRepository(sessions)
 with sessions() as session:
  item=r.create("workspace","media.mp4",session=session,commit=False)
  assert item.id and r.get_by_id("workspace",item.id) is None
  session.rollback()
 assert r.list_for_workspace("workspace")==[]
