"""Application-layer use cases for the local desktop client."""
from app.application.composition import ApplicationContainer, compose_application
from app.application.projects import ProjectApplicationService, ProjectStore
__all__=["ApplicationContainer","compose_application","ProjectApplicationService","ProjectStore"]
