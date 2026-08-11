def scheduled_publish_placeholder(context,job,payload):
 ws=context.services.workspaces.resolve(job.workspace_id)
 project=context.services.projects.resolve(ws.id,job.project_id)
 if not ws or not project:raise ValueError("Schedule ownership mismatch")
 return {"scheduled_placeholder_processed":True,"workspace_id":ws.id,"project_id":project.id}
