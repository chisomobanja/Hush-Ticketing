"""Repository contracts consumed by the service layer.

Concrete implementations live in ``backend/repositories``. Repositories own all
database access and share one transaction / session per request. Services call
``flush``-like methods through these interfaces but never commit; the
controller/route layer commits or rolls back the unit of work.

All list methods return detached/serializable entities; repositories must not
rely on lazy loading after returning.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Generic, Protocol, TypeVar
from uuid import UUID

from .entities import (
    Category,
    Notification,
    SlaPolicy,
    Ticket,
    TicketAttachment,
    TicketComment,
    TicketHistory,
    User,
)

T = TypeVar("T")


@dataclass(frozen=True)
class Page(Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int

    @property
    def total_pages(self) -> int:
        if self.page_size <= 0:
            return 0
        return (self.total + self.page_size - 1) // self.page_size

    @property
    def has_next(self) -> bool:
        return self.page * self.page_size < self.total

    @property
    def has_previous(self) -> bool:
        return self.page > 1


@dataclass(frozen=True)
class TicketFilters:
    """Query filters. Repositories apply all non-None fields with AND."""

    search: str | None = None
    statuses: tuple[str, ...] | None = None
    priorities: tuple[str, ...] | None = None
    category_id: int | None = None
    requester_id: UUID | None = None
    assigned_agent_id: UUID | None = None
    unassigned: bool | None = None
    unassigned_or_agent_id: UUID | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None
    # Used by dashboard/report queries: due_at is not null and due_at < value.
    due_before: datetime | None = None


@dataclass(frozen=True)
class CategoryVolumeRow:
    category_id: int | None
    category_name: str | None
    count: int


@dataclass(frozen=True)
class PriorityVolumeRow:
    priority: str
    count: int


@dataclass(frozen=True)
class AgentResolutionRow:
    agent_id: UUID
    agent_name: str
    resolved_count: int


@dataclass(frozen=True)
class TimeMetrics:
    average_first_response_minutes: float | None
    average_resolution_minutes: float | None


class UserRepository(Protocol):
    def get_by_id(self, user_id: UUID) -> User | None:
        """Return a user by primary key."""
        ...

    def list(
        self,
        *,
        role: str | None = None,
        is_active: bool | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[User]:
        """Paginated user listing (newest first is recommended)."""
        ...

    def list_support_staff(self) -> list[User]:
        """All active users whose role is agent or admin."""
        ...

    def save(self, user: User) -> User:
        """Persist changes to an existing user and return the saved entity."""
        ...


class CategoryRepository(Protocol):
    def get_by_id(self, category_id: int) -> Category | None: ...

    def get_by_name(self, name: str) -> Category | None:
        """Case-insensitive lookup by category name."""
        ...

    def list(self, *, active_only: bool = False) -> list[Category]: ...

    def create(self, category: Category) -> Category:
        """Insert and return the category with its generated id populated."""
        ...

    def save(self, category: Category) -> Category: ...


class SlaPolicyRepository(Protocol):
    def get_by_priority(self, priority: str) -> SlaPolicy | None: ...

    def list(self) -> list[SlaPolicy]: ...

    def create(self, policy: SlaPolicy) -> SlaPolicy:
        """Insert and return the policy with its generated id populated."""
        ...

    def save(self, policy: SlaPolicy) -> SlaPolicy: ...


class TicketRepository(Protocol):
    def get_by_id(self, ticket_id: UUID) -> Ticket | None: ...

    def create(self, ticket: Ticket) -> Ticket:
        """Insert the ticket.

        Must populate DB-generated values (``ticket_code`` via the sequence,
        and any server defaults) before returning the persisted entity.
        """
        ...

    def save(self, ticket: Ticket) -> Ticket: ...

    def list(
        self,
        filters: TicketFilters,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[Ticket]:
        """Filtered, paginated listing. Recommended order: created_at DESC."""
        ...

    def count(self, filters: TicketFilters) -> int:
        """Count tickets matching filters (no pagination)."""
        ...

    def list_resolved_before(self, cutoff: datetime) -> list[Ticket]:
        """Resolved tickets with resolved_at <= cutoff, oldest first."""
        ...


class CommentRepository(Protocol):
    def get_by_id(self, comment_id: UUID) -> TicketComment | None: ...

    def create(self, comment: TicketComment) -> TicketComment: ...

    def list_by_ticket(
        self,
        ticket_id: UUID,
        *,
        include_internal: bool,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[TicketComment]:
        """Chronological (created_at ASC) comment thread for a ticket."""
        ...


class AttachmentRepository(Protocol):
    def get_by_id(self, attachment_id: UUID) -> TicketAttachment | None: ...

    def create(self, attachment: TicketAttachment) -> TicketAttachment: ...

    def list_for_ticket(
        self,
        ticket_id: UUID,
        *,
        include_internal_comments: bool,
    ) -> list[TicketAttachment]:
        """Attachments for a ticket (ticket-level + comment-level), oldest first.

        When ``include_internal_comments`` is False, attachments linked to
        internal comments must be excluded.
        """
        ...


class HistoryRepository(Protocol):
    def add(self, entry: TicketHistory) -> TicketHistory:
        """Append an immutable audit entry."""
        ...

    def list_by_ticket(
        self,
        ticket_id: UUID,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[TicketHistory]:
        """Newest-first (created_at DESC) activity history for a ticket."""
        ...


class NotificationRepository(Protocol):
    def get_by_id(self, notification_id: UUID) -> Notification | None: ...

    def create(self, notification: Notification) -> Notification: ...

    def save(self, notification: Notification) -> Notification: ...

    def list_for_user(
        self,
        user_id: UUID,
        *,
        unread_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[Notification]:
        """Newest-first notifications for a user."""
        ...

    def unread_count(self, user_id: UUID) -> int: ...

    def mark_all_read(self, user_id: UUID) -> int:
        """Mark all unread notifications as read; return number changed."""
        ...


class ReportRepository(Protocol):
    """Aggregate queries. Date ranges are inclusive on both ends and apply to
    ``created_at`` unless stated otherwise."""

    def status_counts_for_requester(self, requester_id: UUID) -> dict[str, int]:
        """Ticket counts grouped by status for one requester."""
        ...

    def count_first_response_breached(
        self,
        now: datetime,
        statuses: tuple[str, ...],
    ) -> int:
        """Tickets in ``statuses`` with no first response and
        created_at + sla_policies.first_response_minutes < now."""
        ...

    def volume_by_category(
        self,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> list[CategoryVolumeRow]: ...

    def volume_by_priority(
        self,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> list[PriorityVolumeRow]: ...

    def average_times(
        self,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> TimeMetrics:
        """Averages over tickets created in range that have the relevant
        timestamp: first_responded_at - created_at and resolved_at - created_at."""
        ...

    def resolved_per_agent(
        self,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> list[AgentResolutionRow]:
        """Count tickets by assigned_agent_id where resolved_at is non-null and
        falls inside the range. ``agent_name`` is the assignee's full_name."""
        ...


class RepositorySet(Protocol):
    """Bundle of repositories, all backed by the same session/transaction."""

    users: UserRepository
    categories: CategoryRepository
    sla_policies: SlaPolicyRepository
    tickets: TicketRepository
    comments: CommentRepository
    attachments: AttachmentRepository
    history: HistoryRepository
    notifications: NotificationRepository
    reports: ReportRepository


@dataclass
class RepositoryBundle:
    """Convenience container controllers can instantiate with SQL repositories."""

    users: UserRepository
    categories: CategoryRepository
    sla_policies: SlaPolicyRepository
    tickets: TicketRepository
    comments: CommentRepository
    attachments: AttachmentRepository
    history: HistoryRepository
    notifications: NotificationRepository
    reports: ReportRepository
