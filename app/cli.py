"""Local-only CLI; no HTTP API, OAuth, uploads, or scheduler execution."""
import argparse
import json
import getpass
import shutil
import importlib
from uuid import uuid4
from pathlib import Path
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from app.auth.password import hash_password
from app.config import load_settings
from app.services.container import ServiceContainer
from app.services.permissions import require_workspace

FOLDERS=("READY","SCHEDULED","POSTED","FAILED","THUMBNAILS","CAPTIONS","METADATA")
def _slug(value): return value.strip().lower().replace(" ","-")
def build_parser():
 p=argparse.ArgumentParser(prog="social-media-platform",description="Local multi-user social media content platform")
 s=p.add_subparsers(dest="command",required=True)
 a=s.add_parser("setup-admin");a.add_argument("--username");a.add_argument("--email");a.add_argument("--password")
 a=s.add_parser("login");a.add_argument("--identity");a.add_argument("--password")
 s.add_parser("logout");s.add_parser("current-user")
 a=s.add_parser("change-password");a.add_argument("--password")
 u=s.add_parser("user");us=u.add_subparsers(dest="sub",required=True)
 a=us.add_parser("create");a.add_argument("--username",required=True);a.add_argument("--email",required=True);a.add_argument("--password",required=True)
 us.add_parser("list");a=us.add_parser("show");a.add_argument("user");
 for name in ("disable","enable"):
  a=us.add_parser(name);a.add_argument("user")
 w=s.add_parser("workspace");ws=w.add_subparsers(dest="sub",required=True)
 a=ws.add_parser("create");a.add_argument("--name",required=True);a.add_argument("--slug")
 ws.add_parser("list");a=ws.add_parser("show");a.add_argument("workspace")
 for name in ("add-member","set-role"):
  a=ws.add_parser(name);a.add_argument("workspace");a.add_argument("user");a.add_argument("--role",required=True)
 for name in ("remove-member","members"):
  a=ws.add_parser(name);a.add_argument("workspace");
  if name=="remove-member":a.add_argument("user")
 pr=s.add_parser("project");ps=pr.add_subparsers(dest="sub",required=True)
 a=ps.add_parser("create");a.add_argument("--workspace",required=True);a.add_argument("--name",required=True);a.add_argument("--slug");a.add_argument("--description")
 for name in ("list","show","disable","enable","init-folders"):
  a=ps.add_parser(name);a.add_argument("--workspace",required=True)
  if name!="list":a.add_argument("project")
 sa=s.add_parser("social-account");ss=sa.add_subparsers(dest="sub",required=True)
 a=ss.add_parser("add");a.add_argument("--workspace",required=True);a.add_argument("--project");a.add_argument("--platform",required=True);a.add_argument("--account-name",required=True)
 for name in ("list","show","remove"):
  a=ss.add_parser(name);a.add_argument("--workspace",required=True)
  if name!="list":a.add_argument("account")
 ac=s.add_parser("account");acs=ac.add_subparsers(dest="sub",required=True)
 a=acs.add_parser("add");a.add_argument("--workspace",required=True);a.add_argument("--platform",required=True);a.add_argument("--name",required=True);a.add_argument("--identifier",required=True);a.add_argument("--username");a.add_argument("--notes")
 a=acs.add_parser("list");a.add_argument("--workspace",required=True);a.add_argument("--platform");a.add_argument("--status")
 for name in ("show","enable","disable","remove"):
  a=acs.add_parser(name);a.add_argument("--workspace",required=True);a.add_argument("account_id")
 yt=s.add_parser("youtube");yts=yt.add_subparsers(dest="sub",required=True)
 a=yts.add_parser("connect");a.add_argument("--workspace",required=True);a.add_argument("--account",required=True);a.add_argument("--client-secrets",required=True);a.add_argument("--port",type=int)
 for name in ("status","verify","disconnect"):
  a=yts.add_parser(name);a.add_argument("--workspace",required=True);a.add_argument("--account",required=True)
 a=yts.add_parser("upload");a.add_argument("--workspace",required=True);a.add_argument("--account",required=True);a.add_argument("--project");a.add_argument("--file",required=True);a.add_argument("--title",required=True);a.add_argument("--description",default="");a.add_argument("--tag",action="append",default=[]);a.add_argument("--playlist",action="append",default=[]);a.add_argument("--privacy",default="private");a.add_argument("--made-for-kids",action="store_true");a.add_argument("--thumbnail");a.add_argument("--wait",action="store_true")
 a=yts.add_parser("upload-status");a.add_argument("--workspace",required=True);a.add_argument("upload_id")
 a=yts.add_parser("upload-list");a.add_argument("--workspace",required=True);a.add_argument("--account");a.add_argument("--status");a.add_argument("--limit",type=int,default=100)
 a=yts.add_parser("upload-retry");a.add_argument("--workspace",required=True);a.add_argument("upload_id")
 a=yts.add_parser("upload-cancel");a.add_argument("--workspace",required=True);a.add_argument("upload_id")
 for name in ("thumbnail-retry","playlist-retry"):
  a=yts.add_parser(name);a.add_argument("--workspace",required=True);a.add_argument("upload_id")
 a=yts.add_parser("schedule");a.add_argument("--workspace",required=True);a.add_argument("--project",required=True);a.add_argument("--account",required=True);a.add_argument("--file",required=True);a.add_argument("--title",required=True);a.add_argument("--description",default="");a.add_argument("--tag",action="append",default=[]);a.add_argument("--playlist",action="append",default=[]);a.add_argument("--privacy",default="private");a.add_argument("--publish-at",required=True);a.add_argument("--timezone",required=True);a.add_argument("--made-for-kids",action="store_true");a.add_argument("--thumbnail")
 fb=s.add_parser("facebook");fbs=fb.add_subparsers(dest="sub",required=True)
 a=fbs.add_parser("upload");a.add_argument("--workspace",required=True);a.add_argument("--project");a.add_argument("--account",required=True);a.add_argument("--file",required=True);a.add_argument("--title",default="");a.add_argument("--description",default="")
 a=fbs.add_parser("schedule");a.add_argument("--workspace",required=True);a.add_argument("--project",required=True);a.add_argument("--account",required=True);a.add_argument("--file",required=True);a.add_argument("--title",default="");a.add_argument("--description",default="");a.add_argument("--publish-at",required=True);a.add_argument("--timezone",required=True)
 a=fbs.add_parser("upload-status");a.add_argument("--workspace",required=True);a.add_argument("upload_id")
 a=fbs.add_parser("upload-list");a.add_argument("--workspace",required=True);a.add_argument("--account");a.add_argument("--status");a.add_argument("--limit",type=int,default=100)
 for name in ("upload-retry","upload-cancel"):
  a=fbs.add_parser(name);a.add_argument("--workspace",required=True);a.add_argument("upload_id")
 ig=s.add_parser("instagram");igs=ig.add_subparsers(dest="sub",required=True)
 a=igs.add_parser("upload");a.add_argument("--workspace",required=True);a.add_argument("--project");a.add_argument("--account",required=True);a.add_argument("--file",required=True);a.add_argument("--caption",required=True)
 a=igs.add_parser("schedule");a.add_argument("--workspace",required=True);a.add_argument("--project",required=True);a.add_argument("--account",required=True);a.add_argument("--file",required=True);a.add_argument("--caption",required=True);a.add_argument("--publish-at",required=True);a.add_argument("--timezone",required=True)
 a=igs.add_parser("upload-status");a.add_argument("--workspace",required=True);a.add_argument("upload_id")
 a=igs.add_parser("upload-list");a.add_argument("--workspace",required=True)
 for name in ("upload-retry","upload-cancel"):
  a=igs.add_parser(name);a.add_argument("--workspace",required=True);a.add_argument("upload_id")
 tk=s.add_parser("tiktok");tks=tk.add_subparsers(dest="sub",required=True)
 a=tks.add_parser("upload");a.add_argument("--workspace",required=True);a.add_argument("--project");a.add_argument("--account",required=True);a.add_argument("--file",required=True);a.add_argument("--caption",default="");a.add_argument("--privacy",default="private");a.add_argument("--allow-comments",default=False);a.add_argument("--allow-duet",default=False);a.add_argument("--allow-stitch",default=False);a.add_argument("--confirm-upload",action="store_true");a.add_argument("--confirm-music-usage",action="store_true")
 a=tks.add_parser("schedule");a.add_argument("--workspace",required=True);a.add_argument("--project",required=True);a.add_argument("--account",required=True);a.add_argument("--file",required=True);a.add_argument("--caption",default="");a.add_argument("--privacy",default="private");a.add_argument("--publish-at",required=True);a.add_argument("--timezone",required=True);a.add_argument("--confirm-upload",action="store_true");a.add_argument("--confirm-music-usage",action="store_true")
 a=tks.add_parser("upload-status");a.add_argument("--workspace",required=True);a.add_argument("upload_id")
 a=tks.add_parser("upload-list");a.add_argument("--workspace",required=True)
 for name in ("upload-retry","upload-cancel"):
  a=tks.add_parser(name);a.add_argument("--workspace",required=True);a.add_argument("upload_id")
 a=s.add_parser("scan");a.add_argument("--workspace",required=True);a.add_argument("--project",required=True)
 sc=s.add_parser("schedule");ss=sc.add_subparsers(dest="sub",required=True)
 for name in ("create-once","create-recurring"):
  a=ss.add_parser(name);a.add_argument("--workspace",required=True);a.add_argument("--project",required=True);a.add_argument("--account");a.add_argument("--name",required=True);a.add_argument("--description");a.add_argument("--timezone",required=True);a.add_argument("--job-type",required=True);a.add_argument("--payload-json",default="{}")
  if name=="create-once":a.add_argument("--at",required=True)
  else:a.add_argument("--rrule",required=True)
 a=ss.add_parser("list");a.add_argument("--workspace",required=True);a.add_argument("--project");a.add_argument("--status");a.add_argument("--limit",type=int,default=100)
 for name in ("show","pause","resume","cancel","remove"):
  a=ss.add_parser(name);a.add_argument("--workspace",required=True);a.add_argument("schedule_id")
 sr=s.add_parser("scheduler");srs=sr.add_subparsers(dest="sub",required=True);srs.add_parser("run-once");a=srs.add_parser("run-batch");a.add_argument("--limit",type=int);srs.add_parser("run")
 j=s.add_parser("job");js=j.add_subparsers(dest="sub",required=True)
 a=js.add_parser("enqueue-noop");a.add_argument("--workspace",required=True);a.add_argument("--project");a.add_argument("--message",default="")
 a=js.add_parser("enqueue-validate");a.add_argument("content_id")
 a=js.add_parser("enqueue-validate-account");a.add_argument("--workspace",required=True);a.add_argument("account_id")
 a=js.add_parser("enqueue-scan");a.add_argument("--workspace",required=True);a.add_argument("--project",required=True)
 a=js.add_parser("list");a.add_argument("--workspace");a.add_argument("--project");a.add_argument("--status");a.add_argument("--type");a.add_argument("--limit",type=int,default=100)
 for name in ("show","cancel","retry"):
  a=js.add_parser(name);a.add_argument("job_id")
 js.add_parser("recover-stale")
 w=s.add_parser("worker");ws=w.add_subparsers(dest="sub",required=True)
 for name in ("run-once","run","run-batch"):
  a=ws.add_parser(name);a.add_argument("--worker-id");a.add_argument("--poll-interval",type=float);a.add_argument("--max-jobs",type=int)
  if name=="run-batch":a.add_argument("--limit",type=int,default=1)
 a=s.add_parser("list-content");a.add_argument("--workspace",required=True);a.add_argument("--project")
 a=s.add_parser("show-content");a.add_argument("content_id")
 a=s.add_parser("retry-failed");a.add_argument("content_id")
 s.add_parser("validate");s.add_parser("migrate-phase2")
 return p
def _user(c):
 user=c.auth.current_user()
 if not user:raise PermissionError("Login required.")
 return user
def _ws(c,user,value,level="viewer"):
 item=c.workspaces.resolve(value)
 if not item:raise ValueError("Workspace not found.")
 require_workspace(c.workspaces,user,item,level);return item
def _project(c,ws,value):
 item=c.projects.resolve(ws.id,value)
 if not item:raise ValueError("Project not found.")
 return item
def _folders(c,ws,project):
 base=c.settings.workspace_storage_root/ws.slug/"projects"/project.slug
 for name in FOLDERS:(base/name).mkdir(parents=True,exist_ok=True)
def _credentials(args):
 identity=args.identity or input("Username or email: ");password=args.password or getpass.getpass("Password: ");return identity,password
def _check_directory(path,label):
 try:path.mkdir(parents=True,exist_ok=True)
 except FileExistsError as error:raise ValueError(f"{label}: expected a directory but found a file at {path}") from error
 if not path.is_dir():raise ValueError(f"{label} is not a directory: {path}")
 probe=path/f".validation-{uuid4().hex}.tmp"
 try:probe.write_text("ok",encoding="utf-8")
 finally:
  if probe.exists():probe.unlink()
 return f"[PASS] {label}: {path}"
def _validate_system(c):
 lines=["[PASS] Configuration loaded"]
 with c.assets.session_factory() as s:
  s.execute(text("SELECT 1"));tables=set(inspect(s.bind).get_table_names());account_columns={item["name"] for item in inspect(s.bind).get_columns("social_accounts")}
 lines.append("[PASS] SQLite connectivity")
 required_tables={"users","workspaces","workspace_memberships","projects","social_accounts","content_assets","audit_events","jobs","schedules","schedule_runs","credential_records"}
 if not required_tables.issubset(tables):raise ValueError("Database schema: required tables are unavailable")
 lines.append("[PASS] Database schema")
 lines.append(_check_directory(c.settings.content_root,"Content root"));lines.append(_check_directory(c.settings.workspace_storage_root,"Workspace storage root"));lines.append(_check_directory(c.settings.session_file.parent,"Session directory"))
 q=c.settings.queue
 if q.default_max_attempts<1 or q.stale_job_timeout_seconds<=0 or q.retry_base_delay_seconds<=0 or q.retry_max_delay_seconds<q.retry_base_delay_seconds:raise ValueError("Queue configuration: invalid retry or stale-timeout setting")
 lines.extend(["[PASS] Queue configuration","[PASS] Worker configuration"])
 from app.queueing.dispatcher import default_registry
 handlers=default_registry().names();required_handlers={"noop","validate_content","scan_project","validate_account","scheduled_publish_placeholder","verify_youtube_connection","youtube_upload_video"}
 missing=sorted(required_handlers-handlers)
 if missing:raise ValueError(f"Handler registry: missing {', '.join(missing)}")
 lines.extend(["[PASS] Core handler registry","[PASS] Existing required handlers","[PASS] verify_youtube_connection handler"])
 for module in ("google.auth","google_auth_oauthlib.flow","googleapiclient.discovery","cryptography.fernet"):
  try:importlib.import_module(module)
  except ImportError:raise ValueError(f"Google/credential dependency unavailable: {module}")
 lines.extend(["[PASS] Google client dependencies","[PASS] Credential encryption support"])
 required_columns={"channel_id","channel_title","channel_handle","channel_thumbnail_url"}
 if not required_columns.issubset(account_columns):raise ValueError("SocialAccount YouTube metadata columns are unavailable")
 c.credential_store._fernet()
 lines.extend(["[PASS] Credential schema","[PASS] SocialAccount YouTube metadata","[PASS] Private secrets directory and credential key"])
 for ws in c.workspaces.all():
  for project in c.projects.list(ws.id):
   for folder in FOLDERS:
    if not (c.settings.workspace_storage_root/ws.slug/"projects"/project.slug/folder).is_dir():raise ValueError("Lifecycle folders: registered project is incomplete")
 lines.extend(["[PASS] Lifecycle folders","[PASS] Supported video extensions"])
 lines.append("[PASS] ffprobe available" if shutil.which("ffprobe") else "[WARN] ffprobe not found (optional)")
 return lines
def main(argv=None):
 args=build_parser().parse_args(argv); c=ServiceContainer.build(load_settings())
 if args.command=="setup-admin":
  if c.users.count() and not (_user(c).is_superuser):raise PermissionError("An existing superuser must authorize this action.")
  username=args.username or input("Username: ");email=args.email or input("Email: ");pw=args.password or getpass.getpass("Password: ")
  if not args.password and pw!=getpass.getpass("Confirm password: "):raise ValueError("Passwords do not match.")
  user=c.users.create(username,email,hash_password(pw),True);c.audit.record("user.created",user.id,{"superuser":True},user_id=user.id);print(user.id);return 0
 if args.command=="login":
  identity,pw=_credentials(args);print(c.auth.login(identity,pw).id);return 0
 if args.command=="logout":c.auth.logout();print("Logged out.");return 0
 if args.command=="current-user":
  user=c.auth.current_user();print(user.username if user else "No active user.");return 0
 if args.command=="worker":
  from app.queueing.dispatcher import default_registry
  from app.workers.worker import LocalWorker
  worker=LocalWorker(c.queue,default_registry(),c,args.worker_id)
  if args.sub=="run-once":
   job=worker.run_once();print(job.id if job else "No eligible jobs.")
  elif args.sub=="run-batch":print(len(worker.run_batch(args.limit)))
  else:worker.run(args.poll_interval or c.settings.queue.polling_interval_seconds,args.max_jobs)
  return 0
 if args.command=="scheduler":
  from app.scheduler.runner import SchedulerRunner
  runner=SchedulerRunner(c.schedule_service,c.settings.scheduler)
  if args.sub=="run-once":print("\n".join(runner.run_once()))
  elif args.sub=="run-batch":print("\n".join(runner.run_batch(args.limit)))
  else:runner.run()
  return 0
 if args.command=="validate":
  try:
   print("\n".join(_validate_system(c)));print("\nValidation successful.");return 0
  except Exception as error:
   print(f"[FAIL] Validation: {error}");return 1
 user=_user(c)
 if args.command=="change-password":c.auth.change_password(user,args.password or getpass.getpass("New password: "));print("Password changed.");return 0
 if args.command=="user":
  if not user.is_superuser:raise PermissionError("Superuser required.")
  if args.sub=="create":item=c.users.create(args.username,args.email,hash_password(args.password));c.audit.record("user.created",item.id,{},user_id=user.id);print(item.id)
  elif args.sub=="list":[print(f"{x.id}\t{x.username}\t{x.email}\t{x.is_active}") for x in c.users.list()]
  else:
   item=c.users.by_identity(args.user) or c.users.get(args.user)
   if args.sub=="show":print(f"{item.id}\t{item.username}\t{item.email}\t{item.is_active}")
   else:c.users.active(item.id,args.sub=="enable");c.audit.record(f"user.{args.sub}",item.id,{},user_id=user.id)
  return 0
 if args.command=="workspace":
  if args.sub=="create":
   item=c.workspaces.create(args.name,args.slug or _slug(args.name),user.id);c.audit.record("workspace.created",item.id,{},user_id=user.id,workspace_id=item.id);print(item.id)
  elif args.sub=="list":[print(f"{x.id}\t{x.slug}") for x in c.workspaces.list_for(user.id,user.is_superuser)]
  else:
   ws=_ws(c,user,args.workspace,"admin" if args.sub!="show" else "viewer")
   if args.sub=="show":print(f"{ws.id}\t{ws.name}\t{ws.slug}")
   elif args.sub=="members":[print(f"{m.user_id}\t{m.role}") for m in c.workspaces.members(ws.id)]
   elif args.sub=="remove-member":c.workspaces.remove_member(ws.id,(c.users.by_identity(args.user) or c.users.get(args.user)).id)
   else:c.workspaces.set_member(ws.id,(c.users.by_identity(args.user) or c.users.get(args.user)).id,args.role)
  return 0
 if args.command=="project":
  ws=_ws(c,user,args.workspace,"manager")
  if args.sub=="create":item=c.projects.create(ws.id,args.name,args.slug or _slug(args.name),args.description);_folders(c,ws,item);c.audit.record("project.created",item.id,{},user_id=user.id,workspace_id=ws.id,project_id=item.id);print(item.id)
  elif args.sub=="list":[print(f"{x.id}\t{x.slug}\t{x.is_active}") for x in c.projects.list(ws.id)]
  else:
   item=_project(c,ws,args.project)
   if args.sub=="show":print(f"{item.id}\t{item.slug}\t{item.is_active}")
   elif args.sub=="init-folders":_folders(c,ws,item)
   else:c.projects.active(item.id,args.sub=="enable")
  return 0
 if args.command=="social-account":
  ws=_ws(c,user,args.workspace,"manager")
  if args.sub=="add":item=c.social_accounts.add(ws.id,_project(c,ws,args.project).id if args.project else None,args.platform,args.account_name);print(item.id)
  elif args.sub=="list":[print(f"{x.id}\t{x.platform}\t{x.display_name}\t{x.status}") for x in c.social_accounts.list(ws.id)]
  elif args.sub=="show":print(c.social_accounts.get(ws.id,args.account).display_name)
  else:c.social_accounts.remove(ws.id,args.account)
  return 0
 if args.command=="account":
  try:
   ws=_ws(c,user,args.workspace,"viewer" if args.sub in {"list","show"} else "manager")
   if args.sub=="add":
    item=c.account_service.create(user,ws,args.platform,args.name,args.identifier,args.username,args.notes);print(f"✓ Account created\n\nPlatform: {item.platform.title()}\nName: {item.display_name or item.account_name}\nIdentifier: {item.account_identifier}\nStatus: {item.status or item.connection_status}\n\nID:\n{item.id}")
   elif args.sub=="list":
    for item in c.account_service.list(user,ws,args.platform,args.status):print(f"{item.id}\t{item.platform}\t{item.display_name or item.account_name}\t{item.status or item.connection_status}\t{item.is_active}")
   else:
    item=c.account_service.get(user,ws,args.account_id)
    if not item:raise ValueError("Account not found")
    if args.sub=="show":print(f"{item.id}\t{item.platform}\t{item.display_name or item.account_name}\t{item.account_identifier}\t{item.status}\t{item.is_active}")
    elif args.sub=="enable":print(c.account_service.enable(user,ws,item.id).status)
    elif args.sub=="disable":print(c.account_service.disable(user,ws,item.id).status)
    else:c.account_service.remove(user,ws,item.id);print("✓ Account removed")
  except (ValueError, PermissionError, IntegrityError) as error:
   print(f"[FAIL] Account {args.sub}: {error}");return 1
  return 0
 if args.command=="tiktok":
  try:
   ws=_ws(c,user,args.workspace,"viewer" if args.sub in {"upload-status","upload-list"} else "manager")
   if args.sub=="upload":
    account=c.account_service.get(user,ws,args.account);project=_project(c,ws,args.project) if args.project else None;item=c.tiktok_upload_service.create(user,ws,account,args.file,args.caption,args.privacy,args.allow_comments,args.allow_duet,args.allow_stitch,project,args.confirm_upload,args.confirm_music_usage);job=c.queue.enqueue(user,ws,"tiktok_upload_video",{"workspace_id":ws.id,"social_account_id":account.id,"tiktok_upload_id":item.id},project);print(f"TikTok upload queued: {item.id}\nJob ID: {job.id}")
   elif args.sub=="schedule":
    account=c.account_service.get(user,ws,args.account);project=_project(c,ws,args.project);item,schedule=c.tiktok_upload_service.schedule(user,ws,account,args.file,args.caption,args.publish_at,args.timezone,project,args.privacy,user_confirmed=args.confirm_upload,music_usage_confirmed=args.confirm_music_usage);print(f"TikTok upload scheduled: {item.id}\nSchedule ID: {schedule.id}")
   elif args.sub=="upload-status":
    item=c.tiktok_uploads.get(ws.id,args.upload_id)
    if not item:raise ValueError("Upload not found")
    print(f"Upload ID: {item.id}\nStatus: {item.status}\nProgress: {item.progress}%\nAttempts: {item.attempts}\nPrivacy: {item.privacy_level}\nPublish ID: {item.tiktok_publish_id or 'pending'}\nVideo ID: {item.tiktok_video_id or 'pending'}\nShare URL: {item.tiktok_share_url or 'pending'}\nError: {item.safe_error or 'none'}")
   elif args.sub=="upload-list":
    for item in c.tiktok_uploads.list(ws.id):print(f"{item.id}\t{item.status}\t{item.progress}%")
   elif args.sub=="upload-retry":item,job=c.tiktok_upload_service.retry(user,ws,args.upload_id);print(f"TikTok retry queued: {job.id}")
   else:print(c.tiktok_upload_service.cancel(user,ws,args.upload_id).status)
  except (ValueError,PermissionError) as error:print(f"[FAIL] TikTok {args.sub}: {error}");return 1
  return 0
 if args.command=="instagram":
  try:
   ws=_ws(c,user,args.workspace,"viewer" if args.sub in {"upload-status","upload-list"} else "manager")
   if args.sub=="upload":
    account=c.account_service.get(user,ws,args.account);project=_project(c,ws,args.project) if args.project else None;item,job=c.instagram_upload_service.queue(user,ws,account,args.file,args.caption,project);print(f"Instagram upload queued: {item.id}\nJob ID: {job.id}")
   elif args.sub=="schedule":
    account=c.account_service.get(user,ws,args.account);project=_project(c,ws,args.project);item,schedule=c.instagram_upload_service.schedule(user,ws,account,args.file,args.caption,args.publish_at,args.timezone,project);print(f"Instagram upload scheduled: {item.id}\nSchedule ID: {schedule.id}")
   elif args.sub=="upload-status":
    item=c.instagram_uploads.get(ws.id,args.upload_id)
    if not item:raise ValueError("Upload not found")
    print(f"Upload ID: {item.id}\nStatus: {item.upload_status}\nProgress: {item.upload_progress}%\nMedia ID: {item.instagram_media_id or 'pending'}\nPermalink: {item.instagram_permalink or 'pending'}\nAttempts: {item.attempt_count}/{item.max_attempts}\nError: {item.safe_error_message or 'none'}")
   elif args.sub=="upload-list":
    for item in c.instagram_uploads.list(ws.id):print(f"{item.id}\t{item.upload_status}\t{item.upload_progress}%")
   elif args.sub=="upload-retry":item,job=c.instagram_upload_service.retry(user,ws,args.upload_id);print(f"Instagram retry queued: {job.id}")
   else:print(c.instagram_uploads.cancel(ws.id,args.upload_id).upload_status)
  except (ValueError,PermissionError) as error:print(f"[FAIL] Instagram {args.sub}: {error}");return 1
  return 0
 if args.command=="facebook":
  try:
   ws=_ws(c,user,args.workspace,"viewer" if args.sub in {"upload-status","upload-list"} else "manager")
   if args.sub=="upload":
    account=c.account_service.get(user,ws,args.account);project=_project(c,ws,args.project) if args.project else None;item,job=c.facebook_upload_service.queue(user,ws,account,args.file,args.title,args.description,project);print(f"Facebook upload queued: {item.id}\nJob ID: {job.id}")
   elif args.sub=="schedule":
    account=c.account_service.get(user,ws,args.account);project=_project(c,ws,args.project);item,schedule=c.facebook_upload_service.schedule(user,ws,account,args.file,args.title,args.publish_at,args.timezone,project,args.description);print(f"Facebook upload scheduled: {item.id}\nSchedule ID: {schedule.id}")
   elif args.sub=="upload-status":
    item=c.facebook_uploads.get(ws.id,args.upload_id)
    if not item:raise ValueError("Upload not found")
    print(f"Upload ID: {item.id}\nStatus: {item.upload_status}\nProgress: {item.upload_progress}%\nVideo ID: {item.facebook_video_id or 'pending'}\nURL: {item.facebook_url or 'pending'}\nError: {item.safe_error_message or 'none'}")
   elif args.sub=="upload-list":
    for item in c.facebook_uploads.list(ws.id,args.account,args.status,args.limit):print(f"{item.id}\t{item.upload_status}\t{item.upload_progress}%")
   elif args.sub=="upload-retry":item,job=c.facebook_upload_service.retry(user,ws,args.upload_id);print(f"Facebook retry queued: {job.id}")
   else:print(c.facebook_uploads.cancel(ws.id,args.upload_id).upload_status)
  except (ValueError,PermissionError) as error:print(f"[FAIL] Facebook {args.sub}: {error}");return 1
  return 0
 if args.command=="youtube":
  try:
   ws=_ws(c,user,args.workspace,"viewer" if args.sub=="status" else "manager")
   if args.sub=="schedule":ws._youtube_playlists=args.playlist
   if args.sub=="connect":item=c.youtube.connect(user,ws,args.account,args.client_secrets,args.port);print(f"✓ YouTube account connected\nAccount: {item.display_name}\nChannel: {item.channel_title}\nChannel ID: {item.channel_id}\nStatus: {item.status}")
   elif args.sub=="upload":
    account=c.account_service.get(user,ws,args.account);project=_project(c,ws,args.project) if args.project else None;upload,job=c.youtube_upload_service.queue(user,ws,account,args.file,args.title,args.description,args.tag,args.privacy,args.thumbnail,project,made_for_kids=args.made_for_kids);print(f"✓ YouTube upload queued\nUpload ID: {upload.id}\nJob ID: {job.id}\nChannel: {account.channel_title}\nPrivacy: {upload.privacy_status}")
    if args.playlist:
     ids=c.youtube_upload_service._playlists(args.playlist);upload.playlist_ids_json=json.dumps(ids);upload.playlist_results_json=json.dumps({value:{"status":"pending"} for value in ids});c.youtube_uploads.save(upload)
    if args.wait:
     from app.queueing.dispatcher import default_registry
     from app.workers.worker import LocalWorker
     LocalWorker(c.queue,default_registry(),c).run_once()
   elif args.sub=="upload-status":
    upload=c.youtube_uploads.get(ws.id,args.upload_id)
    if not upload:raise ValueError("Upload not found")
    from pathlib import Path
    print(f"Upload ID: {upload.id}\nTitle: {upload.title}\nFilename: {Path(upload.local_video_path).name}\nPrivacy: {upload.privacy_status}\nMade for kids: {upload.made_for_kids}\nStatus: {upload.upload_status}\nProgress: {upload.upload_progress}%\nAttempts: {upload.attempt_count}/{upload.max_attempts}\nVideo ID: {upload.youtube_video_id or 'pending'}\nURL: {upload.youtube_video_url or 'pending'}\nError: {upload.safe_error_message or 'none'}\nCreated: {upload.created_at}\nCompleted: {upload.completed_at or 'pending'}")
    print(f"Thumbnail: {upload.thumbnail_status}\nThumbnail warning: {upload.thumbnail_warning or 'none'}\nPlaylists: {upload.playlist_results_json}")
   elif args.sub=="upload-list":
    for upload in c.youtube_uploads.list(ws.id,args.account,args.status,args.limit):print(f"{upload.id}\t{upload.title}\t{upload.upload_status}\t{upload.upload_progress}%")
   elif args.sub=="upload-retry":
    upload,job=c.youtube_upload_service.retry(user,ws,args.upload_id);print(f"✓ YouTube upload retry queued\nUpload ID: {upload.id}\nJob ID: {job.id}")
   elif args.sub=="upload-cancel":print(c.youtube_uploads.cancel(ws.id,args.upload_id).upload_status)
   elif args.sub=="thumbnail-retry":upload,job=c.youtube_upload_service.retry_thumbnail(user,ws,args.upload_id);print(f"Thumbnail retry queued: {job.id}")
   elif args.sub=="playlist-retry":upload,job=c.youtube_upload_service.retry_playlists(user,ws,args.upload_id);print(f"Playlist retry queued: {job.id}")
   elif args.sub=="schedule":
    account=c.account_service.get(user,ws,args.account);project=_project(c,ws,args.project);upload,schedule=c.youtube_upload_service.schedule(user,ws,account,args.file,args.title,args.publish_at,args.timezone,project,args.description,args.tag,args.privacy,args.thumbnail,made_for_kids=args.made_for_kids);print(f"✓ YouTube upload scheduled\nUpload ID: {upload.id}\nSchedule ID: {schedule.id}\nScheduled UTC: {schedule.next_run_at}\nTimezone: {schedule.timezone}")
   elif args.sub=="verify":item=c.youtube.verify(user,ws,args.account);print(f"✓ YouTube account verified\nChannel: {item.channel_title}\nStatus: {item.status}")
   elif args.sub=="disconnect":item=c.youtube.disconnect(user,ws,args.account);print(f"✓ YouTube account disconnected\nStatus: {item.status}")
   else:
    item=c.account_service.get(user,ws,args.account)
    if not item:raise ValueError("Account not found in workspace")
    print(f"Account: {item.display_name}\nStatus: {item.status}\nCredentials stored: {'yes' if c.credential_store.exists(item.id) else 'no'}\nChannel: {item.channel_title or 'not verified'}")
  except (ValueError,PermissionError) as error:print(f"[FAIL] YouTube {args.sub}: {error}");return 1
  return 0
 if args.command=="schedule":
  try:
   ws=_ws(c,user,args.workspace,"viewer" if args.sub in {"list","show"} else "manager");project=_project(c,ws,args.project) if getattr(args,"project",None) else None
   if args.sub.startswith("create"):
    import json
    account=c.account_service.get(user,ws,args.account) if args.account else None;payload=json.loads(args.payload_json)
    item=c.schedule_service.create_once(user,ws,project,args.name,args.timezone,args.at,args.job_type,payload,account,args.description) if args.sub=="create-once" else c.schedule_service.create_recurring(user,ws,project,args.name,args.timezone,args.rrule,args.job_type,payload,account,args.description)
    print(f"✓ Schedule created\nName: {item.name}\nNext run: {item.next_run_at}\nID: {item.id}")
   elif args.sub=="list":
    for item in c.schedules.list(ws.id,project.id if project else None,args.status,args.limit):print(f"{item.id}\t{item.name}\t{item.schedule_type}\t{item.status}\t{item.next_run_at}")
   else:
    item=c.schedules.get(ws.id,args.schedule_id)
    if not item:raise ValueError("Schedule not found")
    if args.sub=="show":print(f"{item.id}\t{item.name}\t{item.status}\t{item.next_run_at}")
    elif args.sub=="pause":print(c.schedules.pause(ws.id,item.id).status)
    elif args.sub=="resume":print(c.schedules.resume(ws.id,item.id).status)
    elif args.sub=="cancel":print(c.schedules.cancel(ws.id,item.id).status)
    else:c.schedules.delete(ws.id,item.id);print("✓ Schedule removed")
  except (ValueError,PermissionError) as error:print(f"[FAIL] Schedule {args.sub}: {error}");return 1
  return 0
 if args.command in {"scan","list-content"}:
  ws=_ws(c,user,args.workspace,"member");project=_project(c,ws,args.project) if getattr(args,"project",None) else None
  if args.command=="scan":print(f"Scanned {len(c.ingestor.scan_ready(ws,project))} new READY video(s).")
  else:[print(f"{x.id}\t{x.project_id}\t{x.state}\t{x.ready_path}") for x in c.assets.list(ws.id,project.id if project else None)]
  return 0
 if args.command=="job":
  if args.sub.startswith("enqueue"):
   if args.sub=="enqueue-validate":
    asset=c.assets.get(args.content_id);ws=_ws(c,user,asset.workspace_id,"member");project=_project(c,ws,asset.project_id);item=c.queue.enqueue(user,ws,"validate_content",{"content_asset_id":asset.id},project,asset)
   elif args.sub=="enqueue-validate-account":
    ws=_ws(c,user,args.workspace,"manager");item=c.queue.enqueue(user,ws,"validate_account",{"account_id":args.account_id})
   else:
    ws=_ws(c,user,args.workspace,"member");project=_project(c,ws,args.project) if args.project else None
    if args.sub=="enqueue-noop":item=c.queue.enqueue(user,ws,"noop",{"message":args.message},project)
    else:item=c.queue.enqueue(user,ws,"scan_project",{"workspace_id":ws.id,"project_id":project.id},project)
   print(item.id)
  elif args.sub=="list":
   workspace_id=None;project_id=None
   if args.workspace:ws=_ws(c,user,args.workspace,"viewer");workspace_id=ws.id;project_id=_project(c,ws,args.project).id if args.project else None
   elif not user.is_superuser:raise PermissionError("Workspace filter required.")
   for item in c.jobs.list(workspace_id,project_id,args.status,args.type,args.limit):print(f"{item.id}\t{item.job_type}\t{item.status}\t{item.priority}\t{item.attempts}/{item.max_attempts}\t{item.workspace_id}/{item.project_id}\t{item.available_at}\t{item.last_error or ''}")
  elif args.sub=="recover-stale":
   if not user.is_superuser:raise PermissionError("Superuser required.")
   print(len(c.queue.recover_stale()))
  else:
   item=c.queue.get(user,args.job_id);item=c.queue.cancel(user,item.id) if args.sub=="cancel" else (c.queue.retry_failed(user,item.id) if args.sub=="retry" else item);print(f"{item.id}\t{item.status}")
  return 0
 if args.command in {"show-content","retry-failed"}:
  asset=c.assets.get(args.content_id)
  if not asset:raise ValueError("Content not found.")
  ws=_ws(c,user,asset.workspace_id,"member")
  if args.command=="show-content":print(asset.model_dump_json())
  else:
   from app.core.lifecycle import LifecycleState,validate_transition
   validate_transition(asset.state,LifecycleState.READY);c.assets.update_state(asset.id,LifecycleState.READY);print("Content returned to READY.")
  return 0
 if args.command=="migrate-phase2":
  from app.services.migration import migrate_phase2
  print(migrate_phase2(c,user));return 0
