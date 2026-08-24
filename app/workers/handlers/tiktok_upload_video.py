from pathlib import Path
from datetime import datetime,timezone
def _safe(error):
 text=str(error).lower()
 return "TikTok upload temporarily unavailable." if any(x in text for x in ("timeout","rate","temporary","pending")) else "TikTok upload could not be completed."
def tiktok_upload_video(context,job,payload):
 if set(payload)!={"workspace_id","social_account_id","tiktok_upload_id"} or payload["workspace_id"]!=job.workspace_id:raise ValueError("invalid TikTok upload job payload")
 services=context.services;upload=services.tiktok_uploads.get(payload["workspace_id"],payload["tiktok_upload_id"])
 if not upload:raise ValueError("TikTok upload record was not found")
 if upload.status=="cancelled":return {"tiktok_upload_id":upload.id,"status":"cancelled"}
 if upload.status=="completed" or upload.tiktok_publish_id:return {"tiktok_upload_id":upload.id,"status":"completed","publish_id":upload.tiktok_publish_id}
 account=services.accounts.get(upload.workspace_id,upload.connected_account_id)
 if not account or account.id!=payload["social_account_id"] or account.platform!="tiktok" or account.status!="connected" or not getattr(account,"is_active",True):raise ValueError("Connected TikTok account is required")
 if not Path(upload.local_file_path).is_file():raise ValueError("video file was not found")
 try:
  credentials=services.credential_store.load(account.id);boundary=services.tiktok_boundary;upload.status="uploading";upload.attempts+=1;upload.progress=5;services.tiktok_uploads.save(upload)
  session=boundary.initialise(credentials,upload)
  if not isinstance(session,dict):raise ValueError("Malformed TikTok initialisation response")
  transfer=boundary.transfer(credentials,upload,session);upload.progress=50;services.tiktok_uploads.save(upload)
  publication=boundary.publish(credentials,upload,transfer)
  if not isinstance(publication,dict) or not publication.get("publish_id"):raise ValueError("Malformed TikTok publication response")
  result=boundary.poll(credentials,publication["publish_id"])
  if not isinstance(result,dict) or str(result.get("status","")).upper() not in {"COMPLETED","SUCCESS","PUBLISH_COMPLETE","SEND_TO_USER_INBOX"}:raise RuntimeError("TikTok processing pending")
  upload.tiktok_publish_id=publication["publish_id"];upload.tiktok_video_id=result.get("video_id") or next(iter(result.get("publicaly_available_post_id") or []),None);upload.tiktok_share_url=result.get("share_url");upload.status="completed";upload.progress=100;upload.completed_at=datetime.now(timezone.utc);services.tiktok_uploads.save(upload)
  return {"tiktok_upload_id":upload.id,"publish_id":upload.tiktok_publish_id,"status":"completed"}
 except Exception as error:
  upload.status="failed";upload.safe_error=_safe(error);services.tiktok_uploads.save(upload);raise
