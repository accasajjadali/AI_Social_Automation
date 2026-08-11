import pytest
from sqlalchemy.exc import IntegrityError
from app.database.session import create_database,create_session_factory
from app.repositories.publish_projects import PublishProjectRepository
from app.repositories.publish_project_items import PublishProjectItemRepository
def test_publish_project_item_repository(tmp_path):
 url=f"sqlite:///{tmp_path/'items.sqlite3'}";create_database(url);sessions=create_session_factory(url);projects=PublishProjectRepository(sessions);items=PublishProjectItemRepository(sessions);project=projects.create("workspace","file.mp4")
 item=items.create(project.id,"youtube","upload-1");assert item.id and items.get_by_id(item.id).id==item.id and items.count_for_project(project.id)==1 and items.find_by_project_and_platform(project.id,"youtube")[0].id==item.id
 with pytest.raises(IntegrityError):items.create(project.id,"youtube","upload-1")
 with sessions() as s:
  pending=items.create(project.id,"facebook","upload-2",session=s,commit=False);assert pending.id;s.rollback()
 assert len(items.list_for_project(project.id))==1
