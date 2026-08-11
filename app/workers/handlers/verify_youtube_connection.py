def verify_youtube_connection(context,job,payload):
 ws=context.services.workspaces.resolve(job.workspace_id)
 user=context.services.users.get(job.created_by_user_id)
 account_id=payload["social_account_id"]
 account=context.services.youtube.verify(user,ws,account_id)
 return {"social_account_id":account.id,"status":account.status,"verified":True}
