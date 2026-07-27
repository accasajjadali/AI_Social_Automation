from app.pipeline.validation import validate_asset
def validate_content(context,job,payload):
 asset=context.services.assets.get(payload["content_asset_id"])
 if not asset or asset.workspace_id!=job.workspace_id or asset.project_id!=job.project_id:raise ValueError("Content ownership mismatch")
 validate_asset(asset);return {"content_asset_id":asset.id,"valid":True,"state":asset.state.value}
