def facebook_upload_video(context,job,payload):
 if set(payload)!={"workspace_id","social_account_id","facebook_upload_id"} or payload["workspace_id"]!=job.workspace_id:raise ValueError("invalid Facebook upload job payload")
 item=context.services.facebook_upload_service.perform(payload["facebook_upload_id"])
 return {"facebook_upload_id":item.id,"facebook_video_id":item.facebook_video_id,"status":item.upload_status}
