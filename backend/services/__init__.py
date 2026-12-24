"""Business-logic layer for the IT Support Ticketing System.

Controllers should import services from here (or their specific modules) and
inject a RepositoryBundle backed by a single database session.
"""

from .attachments import AttachmentInput, AttachmentService, validate_attachment_input
from .catalog import CategoryService, SlaPolicyService
from .comments import CommentService
from .constants import (
    AUTO_CLOSE_AFTER_HOURS,
    DEFAULT_PRIORITY,
    PRIORITIES,
    REOPEN_WINDOW_HOURS,
    ROLES,
    STATUSES,
)
from .contracts import (
    AgentResolutionRow,
    CategoryVolumeRow,
    Page,
    PriorityVolumeRow,
    RepositoryBundle,
    RepositorySet,
    TicketFilters,
    TimeMetrics,
)
from .entities import (
    Category,
    Notification,
    SlaPolicy,
    SendBack,   
    Ticket,
    TicketAttachment,
    TicketComment,
    TicketHistory,
    User,
)
from .errors import (
    ConfigurationError,
    ConflictError,
    InvalidTransition,
    NotFoundError,
    PermissionDenied,
    ServiceError,
    ValidationError,
)
from .history import HistoryService
from .notifications import NotificationService
from .reports import (
    AdminReport,
    AgentDashboard,
    EndUserDashboard,
    ReportService,
    admin_report_csv,
)
from .sla import SlaService
from .tickets import TicketService
from .users import UserService

__all__ = [
    "AdminReport",
    "AgentDashboard",
    "AgentResolutionRow",
    "AttachmentInput",
    "AttachmentService",
    "AUTO_CLOSE_AFTER_HOURS",
    "Category",
    "CategoryService",
    "CategoryVolumeRow",
    "CommentService",
    "ConfigurationError",
    "ConflictError",
    "DEFAULT_PRIORITY",
    "EndUserDashboard",
    "HistoryService",
    "InvalidTransition",
    "Notification",
    "NotificationService",
    "NotFoundError",
    "Page",
    "PermissionDenied",
    "PRIORITIES",
    "PriorityVolumeRow",
    "REOPEN_WINDOW_HOURS",
    "ReportService",
    "RepositoryBundle",
    "RepositorySet",
    "ROLES",
    "ServiceError",
    "SlaPolicy",
    "SlaPolicyService",
    "SlaService",
    "STATUSES",
    "Ticket",
    "TicketAttachment",
    "TicketComment",
    "TicketFilters",
    "TicketHistory",
    "TicketService",
    "TimeMetrics",
    "User",
    "UserService",
    "ValidationError",
    "admin_report_csv",
    "validate_attachment_input",
]
