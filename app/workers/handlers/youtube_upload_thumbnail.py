def youtube_upload_thumbnail(context,job,payload):
 if payload["workspace_id"]!=job.workspace_id:raise ValueError("upload workspace mismatch")
 upload=context.services.youtube_upload_service.perform_thumbnail(payload["youtube_upload_id"])
 return {"youtube_upload_id":upload.id,"thumbnail_status":upload.thumbnail_status}
