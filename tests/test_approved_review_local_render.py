from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, inspect, text

from app.application.approved_review_renderer import ApprovedReviewRenderError, ApprovedReviewRenderService, SAFE_OPERATIONS, _sha256_file, build_approved_review_plan
from app.application.folder_routing import FolderAccountMapping, MappingSourceFile, SourceFolder
from app.application.video_vision_analysis import VideoVisionDraft
from app.database.migrations import CURRENT_SCHEMA_VERSION, apply_migrations
from app.database.models import FolderSourceFileRecord, SocialAccount, User, Workspace
from app.database.session import create_database, create_session_factory
from app.domain.publishing import PublishingPlatform
from app.repositories.approved_review_renders import ApprovedReviewRenderRepository
from app.repositories.folder_routing import FolderRoutingRepository
from app.repositories.folder_video_reviews import FolderVideoReviewRepository


DRAFT = VideoVisionDraft("Summary", "Start with the reveal", "Title", "Description",
    ("one", "two", "three", "four", "five"), ("#One", "#Two", "#Three"),
    "Mute the result and use fast start; $(touch hacked) -filter_complex evil")


def setup(tmp_path, runner=None):
    database=tmp_path/"render.sqlite3";url=f"sqlite:///{database.as_posix()}";create_database(url);sessions=create_session_factory(url)
    with sessions.begin() as s:
        s.add(User(id="u",username="u",email="u@test",password_hash="x"));s.add_all((Workspace(id="wa",name="A",slug="a",owner_user_id="u"),Workspace(id="wb",name="B",slug="b",owner_user_id="u")));s.add(SocialAccount(id="a",workspace_id="wa",platform="youtube",account_name="A",display_name="A",account_identifier="channel"))
    routing=FolderRoutingRepository(sessions);routing.create_folder(SourceFolder("f","wa",str(tmp_path/"videos"),"F"));routing.create_mapping(FolderAccountMapping("m","wa","f","a",PublishingPlatform.YOUTUBE,"channel"))
    source_path=tmp_path/"selected.mp4";source_path.write_bytes(b"original")
    routing.get_or_create_source_file(MappingSourceFile("s","wa","m","fingerprint",str(source_path)))
    reviews=FolderVideoReviewRepository(sessions);repository=ApprovedReviewRenderRepository(sessions)
    if runner is None:
        def runner(args,**kwargs): Path(args[-1]).write_bytes(b"rendered");return SimpleNamespace(returncode=0,stdout="",stderr="")
    service=ApprovedReviewRenderService(repository,routing,reviews,tmp_path/"outputs",runner=runner,timeout_seconds=25)
    return database,sessions,routing,reviews,repository,service,source_path


def test_rendered_output_hashing_is_streamed(tmp_path, monkeypatch):
    target = tmp_path / "large-output.mp4"
    payload = b"x" * (2 * 1024 * 1024 + 17)
    target.write_bytes(payload)
    monkeypatch.setattr(Path, "read_bytes", lambda self: (_ for _ in ()).throw(AssertionError("whole-file read")))
    assert _sha256_file(target) == sha256(payload).hexdigest()


def test_v10_migration_adds_plan_and_result_persistence(tmp_path):
    engine=create_engine(f"sqlite:///{(tmp_path/'v9.sqlite3').as_posix()}")
    with engine.begin() as c:
        c.execute(text("CREATE TABLE application_migrations(version INTEGER PRIMARY KEY,applied_at TEXT NOT NULL)"))
        for version in range(1,10):c.execute(text("INSERT INTO application_migrations VALUES(:v,CURRENT_TIMESTAMP)"),{"v":version})
    assert apply_migrations(engine)==CURRENT_SCHEMA_VERSION==11
    assert {"plan_json","output_hash","status","progress","safe_error_code","created_at","updated_at"}<={x["name"] for x in inspect(engine).get_columns("approved_review_renders")}


def test_approval_and_fingerprint_gate_and_allowlisted_plan(tmp_path):
    _db,sessions,routing,reviews,_repo,service,_source=setup(tmp_path)
    with pytest.raises(ApprovedReviewRenderError,match="approved"):service.render("wa","m","s")
    reviews.save_draft("wa","m","s",DRAFT)
    with pytest.raises(ApprovedReviewRenderError,match="approved"):service.render("wa","m","s")
    review=reviews.approve("wa","m","s",DRAFT);source=routing.list_source_files("wa","m")[0]
    plan=build_approved_review_plan("wa","m",source,review)
    assert set(plan.operations)<=SAFE_OPERATIONS and plan.operations==("transcode_h264","scale_crop_vertical_1080x1920","remove_audio","faststart")
    with sessions.begin() as s:s.get(FolderSourceFileRecord,"s").source_fingerprint="changed"
    with pytest.raises(ApprovedReviewRenderError,match="approved"):service.render("wa","m","s")


def test_ffmpeg_arguments_are_bounded_literal_and_source_is_preserved(tmp_path):
    calls=[]
    def runner(args,**kwargs):calls.append((args,kwargs));Path(args[-1]).write_bytes(b"rendered");return SimpleNamespace(returncode=0,stdout="",stderr="")
    _db,_sessions,routing,reviews,repository,service,source=setup(tmp_path,runner);reviews.approve("wa","m","s",DRAFT)
    result=service.render("wa","m","s")
    args,kwargs=calls[0]
    assert kwargs=={"shell":False,"capture_output":True,"text":True,"timeout":25,"check":False}
    assert str(source.resolve()) in args and "$(touch hacked)" not in args and "-filter_complex" not in args
    assert "comment=Start with the reveal" in args and args[-1].endswith(".mp4")
    assert source.read_bytes()==b"original" and Path(result.output_path).read_bytes()==b"rendered"
    assert result.output_hash==sha256(b"rendered").hexdigest() and json.loads(result.plan_json)["editing_guidance"]==DRAFT.edit_guidance
    assert repository.get("wa","m","s",result.id).status=="completed"


def test_only_current_approved_completed_render_is_schedulable(tmp_path):
    _db, _sessions, _routing, reviews, _repository, service, _source = setup(tmp_path)
    reviews.approve("wa", "m", "s", DRAFT)
    completed = service.render("wa", "m", "s")
    assert service.current_completed("wa", "m", "s").id == completed.id

    edited = VideoVisionDraft(
        DRAFT.summary, DRAFT.hook, "Edited title", DRAFT.description,
        DRAFT.tags, DRAFT.hashtags, DRAFT.edit_guidance,
    )
    reviews.save_draft("wa", "m", "s", edited)
    assert service.current_completed("wa", "m", "s") is None


def test_idempotency_restart_scope_and_offline_result(tmp_path):
    calls=[]
    def runner(args,**kwargs):calls.append(args);Path(args[-1]).write_bytes(b"rendered");return SimpleNamespace(returncode=0,stdout="",stderr="")
    database,_sessions,routing,reviews,_repository,service,_source=setup(tmp_path,runner);reviews.approve("wa","m","s",DRAFT)
    first=service.render("wa","m","s");second=service.render("wa","m","s")
    assert first.id==second.id and len(calls)==1 and len(routing.list_outputs("wa","m"))==1
    sessions2=create_session_factory(f"sqlite:///{database.as_posix()}")
    rebuilt=ApprovedReviewRenderService(ApprovedReviewRenderRepository(sessions2),FolderRoutingRepository(sessions2),FolderVideoReviewRepository(sessions2),tmp_path/"outputs",runner=runner)
    assert rebuilt.status("wa","m","s").id==first.id and rebuilt.render("wa","m","s").id==first.id and len(calls)==1
    for scope in (("wb","m","s"),("wa","other","s"),("wa","m","other")):
        with pytest.raises(ApprovedReviewRenderError,match="unavailable"):rebuilt.render(*scope)


def test_failure_is_sanitized_and_cleans_atomic_partial(tmp_path):
    def runner(args,**kwargs):Path(args[-1]).write_bytes(b"partial");return SimpleNamespace(returncode=2,stdout="",stderr="private raw error")
    _db,_sessions,_routing,reviews,repository,service,source=setup(tmp_path,runner);reviews.approve("wa","m","s",DRAFT)
    with pytest.raises(ApprovedReviewRenderError,match="did not complete safely") as error:service.render("wa","m","s")
    assert "private" not in str(error.value) and source.read_bytes()==b"original"
    assert not list((tmp_path/"outputs").rglob("*.mp4")) and not list((tmp_path/"outputs").rglob(".approved-render-*"))
    status=repository.latest("wa","m","s");assert status.status=="failed" and status.safe_error_code=="local_render_failed"
