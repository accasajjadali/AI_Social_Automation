"""SQLite persistence mapper for immutable editing-domain projects."""
from sqlalchemy import select, delete
from dataclasses import replace
from uuid import uuid4
from app.database.models import EditingProjectRecord, EditingTrackRecord, EditingClipRecord, EditingSubtitleCueRecord, MediaAsset
from app.domain.editing import Clip, FrameRate, MediaReference, Project, TimeValue, Timeline, Track, TrackType
from app.domain.editing.audio import AudioPlan, Fade
from app.domain.editing.subtitles import SubtitleCue, SubtitleTrack

class EditingProjectRepository:
    def __init__(self, sessions): self.sessions=sessions
    def save(self, project:Project, workspace_id:str|None=None) -> Project:
        with self.sessions.begin() as session:
            existing=session.get(EditingProjectRecord,project.id)
            if existing:
                track_ids=[row[0] for row in session.execute(select(EditingTrackRecord.id).where(EditingTrackRecord.project_id==project.id))]
                if track_ids: session.execute(delete(EditingClipRecord).where(EditingClipRecord.track_id.in_(track_ids)))
                session.execute(delete(EditingTrackRecord).where(EditingTrackRecord.project_id==project.id))
                existing.name=project.name; existing.frame_rate_numerator=project.timeline.frame_rate.numerator; existing.frame_rate_denominator=project.timeline.frame_rate.denominator; existing.duration_numerator=project.timeline.duration.numerator; existing.duration_denominator=project.timeline.duration.denominator
            else:
                session.add(EditingProjectRecord(id=project.id,workspace_id=workspace_id,name=project.name,frame_rate_numerator=project.timeline.frame_rate.numerator,frame_rate_denominator=project.timeline.frame_rate.denominator,duration_numerator=project.timeline.duration.numerator,duration_denominator=project.timeline.duration.denominator))
            for position,track in enumerate(project.timeline.tracks):
                session.add(EditingTrackRecord(id=track.id,project_id=project.id,name=track.name,track_type=track.track_type.value,position=position))
                for clip_position,clip in enumerate(track.clips):
                    for value in (clip.timeline_start,clip.source_in,clip.source_out):
                        if value.denominator<=0: raise ValueError("time denominator must be positive")
                    session.add(EditingClipRecord(id=clip.id,track_id=track.id,media_asset_id=clip.media.asset.id,position=clip_position,timeline_start_numerator=clip.timeline_start.numerator,timeline_start_denominator=clip.timeline_start.denominator,source_in_numerator=clip.source_in.numerator,source_in_denominator=clip.source_in.denominator,source_out_numerator=clip.source_out.numerator,source_out_denominator=clip.source_out.denominator))
        return project
    def load(self, project_id:str) -> Project|None:
        with self.sessions() as session:
            record=session.get(EditingProjectRecord,project_id)
            if record is None:return None
            tracks=[]
            for row in session.scalars(select(EditingTrackRecord).where(EditingTrackRecord.project_id==project_id).order_by(EditingTrackRecord.position)).all():
                clips=[]
                for clip in session.scalars(select(EditingClipRecord).where(EditingClipRecord.track_id==row.id).order_by(EditingClipRecord.position)).all():
                    asset=session.get(MediaAsset,clip.media_asset_id)
                    if asset is None: raise ValueError(f"media asset missing: {clip.media_asset_id}")
                    clips.append(Clip(MediaReference(asset),TimeValue(f"{clip.timeline_start_numerator}/{clip.timeline_start_denominator}"),TimeValue(f"{clip.source_in_numerator}/{clip.source_in_denominator}"),TimeValue(f"{clip.source_out_numerator}/{clip.source_out_denominator}"),clip.id))
                tracks.append(Track(row.name,TrackType(row.track_type),tuple(clips),row.id))
            return Project(record.name,Timeline(FrameRate(record.frame_rate_numerator,record.frame_rate_denominator),TimeValue(f"{record.duration_numerator}/{record.duration_denominator}"),tuple(tracks)),record.id,record.created_at,record.updated_at)
    def list(self, workspace_id:str|None=None):
        with self.sessions() as session:
            statement=select(EditingProjectRecord).order_by(EditingProjectRecord.updated_at.desc())
            if workspace_id is not None: statement=statement.where(EditingProjectRecord.workspace_id==workspace_id)
            return tuple(session.scalars(statement).all())
    def recent(self, limit:int=10, workspace_id:str|None=None): return self.list(workspace_id)[:limit]
    def duplicate(self, project_id:str, name:str|None=None)->Project:
        original=self.load(project_id)
        if original is None: raise KeyError(project_id)
        tracks=[]
        for track in original.timeline.tracks:
            clips=tuple(replace(clip,id=str(uuid4())) for clip in track.clips)
            tracks.append(replace(track,id=str(uuid4()),clips=clips))
        duplicate=replace(original,id=str(uuid4()),name=(name or f"{original.name} copy"),timeline=replace(original.timeline,tracks=tuple(tracks)))
        return self.save(duplicate)
    def rename(self,project_id:str,name:str):
        if not name.strip():raise ValueError("project name is required")
        with self.sessions.begin() as session:
            record=session.get(EditingProjectRecord,project_id)
            if record is None:raise KeyError(project_id)
            record.name=name.strip()
    def delete(self,project_id:str):
        with self.sessions.begin() as session:
            ids=[row[0] for row in session.execute(select(EditingTrackRecord.id).where(EditingTrackRecord.project_id==project_id))]
            if ids:session.execute(delete(EditingClipRecord).where(EditingClipRecord.track_id.in_(ids)))
            session.execute(delete(EditingTrackRecord).where(EditingTrackRecord.project_id==project_id)); session.execute(delete(EditingProjectRecord).where(EditingProjectRecord.id==project_id))
    def save_subtitles(self, track_id:str, subtitles:SubtitleTrack):
        with self.sessions.begin() as session:
            session.execute(delete(EditingSubtitleCueRecord).where(EditingSubtitleCueRecord.track_id==track_id))
            for position,cue in enumerate(subtitles.cues):
                session.add(EditingSubtitleCueRecord(id=f"{track_id}:{position}",track_id=track_id,position=position,text=cue.text,start_numerator=cue.start.numerator,start_denominator=cue.start.denominator,end_numerator=cue.end.numerator,end_denominator=cue.end.denominator))
    def load_subtitles(self, track_id:str)->SubtitleTrack:
        with self.sessions() as session:
            rows=session.scalars(select(EditingSubtitleCueRecord).where(EditingSubtitleCueRecord.track_id==track_id).order_by(EditingSubtitleCueRecord.position)).all()
            return SubtitleTrack(tuple(SubtitleCue(TimeValue(f"{row.start_numerator}/{row.start_denominator}"),TimeValue(f"{row.end_numerator}/{row.end_denominator}"),row.text) for row in rows))
    def update_audio_plan(self, clip_id:str, plan:AudioPlan):
        def pair(fade): return (fade.start.numerator,fade.start.denominator,fade.duration.numerator,fade.duration.denominator) if fade else (None,None,None,None)
        with self.sessions.begin() as session:
            clip=session.get(EditingClipRecord,clip_id)
            if clip is None: raise KeyError(clip_id)
            a,b,c,d=pair(plan.fade_in); e,f,g,h=pair(plan.fade_out)
            clip.muted=plan.muted; clip.gain_millibels=round(plan.gain_db*1000); clip.fade_in_start_numerator=a;clip.fade_in_start_denominator=b;clip.fade_in_duration_numerator=c;clip.fade_in_duration_denominator=d;clip.fade_out_start_numerator=e;clip.fade_out_start_denominator=f;clip.fade_out_duration_numerator=g;clip.fade_out_duration_denominator=h;clip.normalize=plan.normalize;clip.duck_against=plan.duck_against
    def load_audio_plan(self, clip_id:str)->AudioPlan:
        with self.sessions() as session:
            clip=session.get(EditingClipRecord,clip_id)
            if clip is None: raise KeyError(clip_id)
            def fade(a,b,c,d): return Fade(TimeValue(f"{a}/{b}"),TimeValue(f"{c}/{d}")) if a is not None else None
            return AudioPlan(clip.gain_millibels/1000,clip.muted,fade(clip.fade_in_start_numerator,clip.fade_in_start_denominator,clip.fade_in_duration_numerator,clip.fade_in_duration_denominator),fade(clip.fade_out_start_numerator,clip.fade_out_start_denominator,clip.fade_out_duration_numerator,clip.fade_out_duration_denominator),clip.normalize,clip.duck_against)
