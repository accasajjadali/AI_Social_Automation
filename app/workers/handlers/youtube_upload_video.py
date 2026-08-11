def youtube_upload_video(context,job,payload):
 if set(payload)!={"workspace_id","social_account_id","youtube_upload_id"}:raise ValueError("invalid upload job payload")
 if payload["workspace_id"]!=job.workspace_id:raise ValueError("upload workspace mismatch")
 upload=context.services.youtube_upload_service.perform(payload["youtube_upload_id"])
 return {"youtube_upload_id":upload.id,"youtube_video_id":upload.youtube_video_id,"url":upload.youtube_video_url,"status":upload.upload_status}
