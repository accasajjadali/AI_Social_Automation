def youtube_upload_playlists(context,job,payload):
 if payload["workspace_id"]!=job.workspace_id:raise ValueError("upload workspace mismatch")
 upload=context.services.youtube_upload_service.perform_playlists(payload["youtube_upload_id"])
 return {"youtube_upload_id":upload.id,"playlist_results":upload.playlist_results_json}
