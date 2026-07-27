from app.database.models import ContentAssetRecord
from app.domain.models import ContentAsset


class AssetRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def add(self, asset: ContentAsset) -> None:
        with self.session_factory() as session:
            session.add(ContentAssetRecord(id=asset.id, workspace_id=asset.workspace_id, project_id=asset.project_id, niche=None, ready_path=asset.ready_path, sha256=asset.sha256, media_type=asset.media_type, state=asset.state.value, created_at=asset.created_at))
            session.commit()

    def find_by_sha256(self, digest: str, project_id: str | None = None) -> ContentAsset | None:
        with self.session_factory() as session:
            query = session.query(ContentAssetRecord).filter_by(sha256=digest)
            if project_id: query = query.filter_by(project_id=project_id)
            record = query.one_or_none()
            return self._to_domain(record) if record else None

    def list(self, workspace_id: str | None = None, project_id: str | None = None) -> list[ContentAsset]:
        with self.session_factory() as session:
            q=session.query(ContentAssetRecord)
            if workspace_id:q=q.filter_by(workspace_id=workspace_id)
            if project_id:q=q.filter_by(project_id=project_id)
            return [self._to_domain(item) for item in q.order_by(ContentAssetRecord.created_at).all()]

    def get(self, asset_id: str) -> ContentAsset | None:
        with self.session_factory() as session:
            record = session.get(ContentAssetRecord, asset_id)
            return self._to_domain(record) if record else None

    def update_state(self, asset_id: str, state, ready_path: str | None = None) -> ContentAsset:
        with self.session_factory() as session:
            record = session.get(ContentAssetRecord, asset_id)
            if record is None:
                raise KeyError(f"Content not found: {asset_id}")
            record.state = state.value
            if ready_path is not None:
                record.ready_path = ready_path
            session.commit()
            session.refresh(record)
            return self._to_domain(record)

    @staticmethod
    def _to_domain(record: ContentAssetRecord) -> ContentAsset:
        return ContentAsset(id=record.id, workspace_id=record.workspace_id, project_id=record.project_id, ready_path=record.ready_path, sha256=record.sha256, media_type=record.media_type, state=record.state, created_at=record.created_at)
