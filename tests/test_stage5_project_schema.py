from app.database.models import Base, EditingClipRecord, EditingProjectRecord, EditingSubtitleCueRecord, EditingTrackRecord
def test_editing_project_schema_uses_explicit_rational_columns():
    tables=Base.metadata.tables
    assert {"editing_projects","editing_tracks","editing_clips","editing_subtitle_cues"} <= set(tables)
    assert "frame_rate_numerator" in tables[EditingProjectRecord.__tablename__].c
    assert "timeline_start_denominator" in tables[EditingClipRecord.__tablename__].c
    assert "start_numerator" in tables[EditingSubtitleCueRecord.__tablename__].c
    assert "position" in tables[EditingTrackRecord.__tablename__].c
