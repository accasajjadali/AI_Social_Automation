from app.queueing.registry import HandlerRegistry
from app.workers.handlers import noop,validate_content,scan_project,validate_account,scheduled_publish_placeholder,verify_youtube_connection,youtube_upload_video
def default_registry():
 registry=HandlerRegistry();registry.register("noop",noop);registry.register("validate_content",validate_content);registry.register("scan_project",scan_project);registry.register("validate_account",validate_account);registry.register("scheduled_publish_placeholder",scheduled_publish_placeholder);registry.register("verify_youtube_connection",verify_youtube_connection);registry.register("youtube_upload_video",youtube_upload_video);return registry
