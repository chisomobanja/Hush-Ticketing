"""Domain exceptions raised by the service layer.

Controllers are responsible for translating these into HTTP responses.
Services never raise framework-specific exceptions.
"""


class ServiceError(Exception):
    """Base class for all business-logic errors."""


class ValidationError(ServiceError):
    """Input failed a business validation rule (HTTP 400)."""


class PermissionDenied(ServiceError):
    """The actor is not allowed to perform this action (HTTP 403)."""


class NotFoundError(ServiceError):
    """A requested resource does not exist (HTTP 404)."""


class ConflictError(ServiceError):
    """The request conflicts with the current state of a resource (HTTP 409)."""


class InvalidTransition(ConflictError):
    """A ticket status transition is not allowed."""


class ConfigurationError(ServiceError):
    """Required server-side configuration is missing (HTTP 500)."""
