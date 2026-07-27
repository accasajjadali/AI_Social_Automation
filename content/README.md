# Workspace content storage

Projects are dynamically stored at `content/workspaces/<workspace-slug>/projects/<project-slug>/`. Each project owns `READY`, `SCHEDULED`, `POSTED`, `FAILED`, `THUMBNAILS`, `CAPTIONS`, and `METADATA`. Scanning reads only videos directly in `READY` and leaves them there. Manifests in `METADATA` are informational exports; SQLite is the operational database.

Project scans may be run directly through the CLI or by the local `scan_project` queue handler. Queue execution never moves content between lifecycle folders automatically.
