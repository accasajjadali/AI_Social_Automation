from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from app.database.models import Base
from app.database.models import EditingProjectRecord, EditingTrackRecord

def test_sqlite_session_factory_enforces_foreign_keys_and_cascades(tmp_path):
    engine=create_engine(f"sqlite:///{(tmp_path / 'editing.db').as_posix()}")
    with engine.begin() as connection: connection.execute(text("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(engine); sessions=sessionmaker(bind=engine,expire_on_commit=False)
    with sessions.begin() as session:
        session.execute(text("PRAGMA foreign_keys=ON")); assert session.execute(text("PRAGMA foreign_keys")).scalar_one()==1
        session.add(EditingProjectRecord(id="project",name="Project",frame_rate_numerator=24,frame_rate_denominator=1,duration_numerator=0,duration_denominator=1))
        session.add(EditingTrackRecord(id="track",project_id="project",name="Track",track_type="VIDEO",position=0))
    with sessions.begin() as session: session.delete(session.get(EditingProjectRecord,"project"))
    with sessions() as session: assert session.get(EditingTrackRecord,"track") is None
