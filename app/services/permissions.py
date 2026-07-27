LEVEL={"viewer":0,"member":1,"manager":2,"admin":3,"owner":4}
def require_workspace(workspaces,user,workspace,minimum="viewer"):
    if user is None or not user.is_active: raise PermissionError("Login required.")
    if user.is_superuser:return
    membership=workspaces.membership(workspace.id,user.id)
    if not membership or LEVEL[membership.role] < LEVEL[minimum]: raise PermissionError("Workspace permission denied.")
