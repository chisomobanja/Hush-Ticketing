"""Service-layer entities mirroring the database tables.

Repositories may return ORM objects with the same attributes or convert rows
into these dataclasses. Keeping these plain dataclasses makes business logic
independent from the ORM and easy to unit-test.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from .constants import (
    DEFAULT_PRIORITY,
    ROLE_END_USER,
    STATUS_OPEN,
)
from .utils import utc_now


@dataclass
class User:
    full_name: str
    email: str
    password_hash: str = ""
    id: UUID = field(default_factory=uuid4)
    role: str = ROLE_END_USER
    department: str | None = None
    is_active: bool = True
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)


@dataclass
class Category:
    name: str
    id: int | None = None
    description: str | None = None
    is_active: bool = True
    created_at: datetime = field(default_factory=utc_now)


@dataclass
class SlaPolicy:
    priority: str
    first_response_minutes: int
    resolution_minutes: int
    id: int | None = None
    updated_at: datetime = field(default_factory=utc_now)


@dataclass
class Ticket:
    title: str
    description: str
    requester_id: UUID
    id: UUID = field(default_factory=uuid4)
    ticket_code: str = ""
    status: str = STATUS_OPEN
    priority: str = DEFAULT_PRIORITY
    category_id: int | None = None
    assigned_agent_id: UUID | None = None
    first_responded_at: datetime | None = None
    resolved_at: datetime | None = None
    closed_at: datetime | None = None
    due_at: datetime | None = None
    satisfaction_rating: int | None = None
    satisfaction_feedback: str | None = None
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)


@dataclass
class TicketComment:
    ticket_id: UUID
    author_id: UUID
    body: str
    id: UUID = field(default_factory=uuid4)
    is_internal: bool = False
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)


@dataclass
class TicketAttachment:
    ticket_id: UUID
    uploaded_by: UUID
    file_name: str
    file_url: str
    mime_type: str
    file_size_bytes: int
    id: UUID = field(default_factory=uuid4)
    comment_id: UUID | None = None
    created_at: datetime = field(default_factory=utc_now)


@dataclass
class TicketHistory:
    ticket_id: UUID
    changed_by: UUID
    field_changed: str
    id: UUID = field(default_factory=uuid4)
    old_value: str | None = None
    new_value: str | None = None
    created_at: datetime = field(default_factory=utc_now)


@dataclass
class Notification:
    user_id: UUID
    title: str
    message: str
    id: UUID = field(default_factory=uuid4)
    ticket_id: UUID | None = None
    is_read: bool = False
    created_at: datetime = field(default_factory=utc_now)
