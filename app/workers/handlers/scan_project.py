def scan_project(context,job,payload):
 if payload["workspace_id"]!=job.workspace_id or payload["project_id"]!=job.project_id:raise ValueError("Project ownership mismatch")
 ws=context.services.workspaces.resolve(job.workspace_id);project=context.services.projects.resolve(ws.id,job.project_id)
 assets=context.services.ingestor.scan_ready(ws,project);return {"discovered":len(assets),"imported":len(assets),"duplicates":0,"rejected":0,"errors":0}
