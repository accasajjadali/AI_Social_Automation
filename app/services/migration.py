"""Explicit, idempotent Phase 2 folder migration; never assigns legacy media silently."""
from pathlib import Path
from app.services.permissions import require_workspace

LEGACY_PROJECTS=("nature_art","dumpster_diving","carpet_cleaning")
def migrate_phase2(container, user, workspace_name="phase2-migration"):
    if not user.is_superuser: raise PermissionError("Superuser required.")
    workspace=container.workspaces.resolve(workspace_name)
    if workspace is None: workspace=container.workspaces.create(workspace_name,workspace_name,user.id)
    report={"workspace_id":workspace.id,"created_projects":[],"legacy_paths_flagged":[]}
    for slug in LEGACY_PROJECTS:
        project=container.projects.resolve(workspace.id,slug)
        if project is None:
            project=container.projects.create(workspace.id,slug.replace("_"," ").title(),slug,"Migrated Phase 2 project")
            report["created_projects"].append(project.id)
        base=container.settings.workspace_storage_root/workspace.slug/"projects"/project.slug
        for folder in ("READY","SCHEDULED","POSTED","FAILED","THUMBNAILS","CAPTIONS","METADATA"):(base/folder).mkdir(parents=True,exist_ok=True)
        legacy=container.settings.content_root/slug
        if legacy.exists() and any(path.name != ".gitkeep" for path in legacy.rglob("*")):
            report["legacy_paths_flagged"].append(str(legacy))
    container.audit.record("migration.phase2",workspace.id,report,user_id=user.id,workspace_id=workspace.id)
    return report
