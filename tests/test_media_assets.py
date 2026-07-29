from app.database.session import create_database,create_session_factory
from app.repositories.media_assets import MediaAssetRepository

def data(w="w",hash="h"):
 return dict(workspace_id=w,media_type="video",source_path="C:/a.mp4",canonical_path="C:/a.mp4",filename="a.mp4",extension=".mp4",mime_type="video/mp4",file_size_bytes=1,content_hash=hash,hash_algorithm="sha256",status="active")
def test_media_asset_persistence_and_soft_delete(tmp_path):
 url=f"sqlite:///{tmp_path/'m.db'}";create_database(url);r=MediaAssetRepository(create_session_factory(url));a=r.create(**data())
 assert a.id and r.get_by_content_hash("w","h").id==a.id and r.get_by_id("other",a.id) is None
 r.soft_delete("w",a.id);assert r.get_by_id("w",a.id) is None and r.get_by_id("w",a.id,True).status=="deleted"
 r.restore_active("w",a.id);assert r.get_active_by_id("w",a.id).status=="active"
def test_media_asset_session_rollback(tmp_path):
 url=f"sqlite:///{tmp_path/'m.db'}";create_database(url);s=create_session_factory(url);r=MediaAssetRepository(s)
 with s() as session:r.create(session=session,commit=False,**data());session.rollback()
 assert r.list_for_workspace("w")==[]
def test_media_asset_repository_persists_supplied_instance(tmp_path):
 url=f"sqlite:///{tmp_path/'m.db'}";create_database(url);r=MediaAssetRepository(create_session_factory(url))
 from app.database.models import MediaAsset
 item=MediaAsset(**data())
 persisted=r.create_asset(item)
 assert persisted is item and item.id and r.get_by_id("w",item.id).id == item.id
