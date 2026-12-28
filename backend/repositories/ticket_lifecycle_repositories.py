"""SQLAlchemy repositories for ticket lifecycle services.

These implementations satisfy the repository protocols in
``services.contracts``. They return plain dataclass entities, convert database
UUIDs to ``uuid.UUID`` values, and execute statements against a shared
session without committing. The controller owns the transaction boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from services.contracts import (
    AgentResolutionRow,
    CategoryVolumeRow,
    Page,
    PriorityVolumeRow,
    TicketFilters,
    TimeMetrics,
)
from services.entities import (
    Category,
    Notification,
    SlaPolicy,
    Ticket,
    TicketAttachment,
    TicketComment,
    TicketHistory,
    User,
)

_USER_COLUMNS = (
    "id, full_name, email, password_hash, role::text AS role, department, "
    "is_active, created_at, updated_at"
)
_CATEGORY_COLUMNS = "id, name, description, is_active, created_at"
_SLA_POLICY_COLUMNS = (
    "id, priority::text AS priority, first_response_minutes, "
    "resolution_minutes, updated_at"
)
_TICKET_COLUMNS = (
    "id, ticket_code, title, description, status::text AS status, "
    "priority::text AS priority, category_id, requester_id, "
    "assigned_agent_id, first_responded_at, resolved_at, closed_at, due_at, "
    "satisfaction_rating, satisfaction_feedback, created_at, updated_at"
)
_HISTORY_COLUMNS = (
    "id, ticket_id, changed_by, field_changed, old_value, new_value, "
    "created_at"
)
_NOTIFICATION_COLUMNS = (
    "id, user_id, ticket_id, title, message, is_read, created_at"
)
_COMMENT_COLUMNS = (
    "id, ticket_id, author_id, body, is_internal, created_at, updated_at"
)
_ATTACHMENT_COLUMNS = (
    "id, ticket_id, comment_id, uploaded_by, file_name, file_url, "
    "mime_type, file_size_bytes, created_at"
)


def _as_uuid(value: Any) -> UUID:
    if isinstance(value, UUID):
        return value
    return UUID(str(value))


def _uuid_or_none(value: Any) -> UUID | None:
    if value is None:
        return None
    return _as_uuid(value)


def user_from_row(row: Any) -> User:
    return User(
        id=_as_uuid(row["id"]),
        full_name=row["full_name"],
        email=row["email"],
        password_hash=row["password_hash"],
        role=row["role"],
        department=row["department"],
        is_active=row["is_active"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def category_from_row(row: Any) -> Category:
    return Category(
        id=row["id"],
        name=row["name"],
        description=row["description"],
        is_active=row["is_active"],
        created_at=row["created_at"],
    )


def sla_policy_from_row(row: Any) -> SlaPolicy:
    return SlaPolicy(
        id=row["id"],
        priority=row["priority"],
        first_response_minutes=row["first_response_minutes"],
        resolution_minutes=row["resolution_minutes"],
        updated_at=row["updated_at"],
    )


def ticket_from_row(row: Any) -> Ticket:
    return Ticket(
        id=_as_uuid(row["id"]),
        ticket_code=row["ticket_code"],
        title=row["title"],
        description=row["description"],
        status=row["status"],
        priority=row["priority"],
        category_id=row["category_id"],
        requester_id=_as_uuid(row["requester_id"]),
        assigned_agent_id=_uuid_or_none(row["assigned_agent_id"]),
        first_responded_at=row["first_responded_at"],
        resolved_at=row["resolved_at"],
        closed_at=row["closed_at"],
        due_at=row["due_at"],
        satisfaction_rating=row["satisfaction_rating"],
        satisfaction_feedback=row["satisfaction_feedback"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def history_from_row(row: Any) -> TicketHistory:
    return TicketHistory(
        id=_as_uuid(row["id"]),
        ticket_id=_as_uuid(row["ticket_id"]),
        changed_by=_as_uuid(row["changed_by"]),
        field_changed=row["field_changed"],
        old_value=row["old_value"],
        new_value=row["new_value"],
        created_at=row["created_at"],
    )


def notification_from_row(row: Any) -> Notification:
    return Notification(
        id=_as_uuid(row["id"]),
        user_id=_as_uuid(row["user_id"]),
        ticket_id=_uuid_or_none(row["ticket_id"]),
        title=row["title"],
        message=row["message"],
        is_read=row["is_read"],
        created_at=row["created_at"],
    )


def comment_from_row(row: Any) -> TicketComment:
    return TicketComment(
        id=_as_uuid(row["id"]),
        ticket_id=_as_uuid(row["ticket_id"]),
        author_id=_as_uuid(row["author_id"]),
        body=row["body"],
        is_internal=row["is_internal"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def attachment_from_row(row: Any) -> TicketAttachment:
    return TicketAttachment(
        id=_as_uuid(row["id"]),
        ticket_id=_as_uuid(row["ticket_id"]),
        comment_id=_uuid_or_none(row["comment_id"]),
        uploaded_by=_as_uuid(row["uploaded_by"]),
        file_name=row["file_name"],
        file_url=row["file_url"],
        mime_type=row["mime_type"],
        file_size_bytes=row["file_size_bytes"],
        created_at=row["created_at"],
    )


@dataclass(frozen=True)
class TicketFilterSQL:
    """WHERE clause and bind parameters derived from ``TicketFilters``."""

    where: str
    params: dict[str, Any]
    expanding: tuple[str, ...] = ()


def build_ticket_filter_clause(filters: TicketFilters) -> TicketFilterSQL:
    """Translate repository filters into SQL conditions."""
    clauses: list[str] = []
    params: dict[str, Any] = {}
    expanding: list[str] = []

    if filters.search is not None:
        clauses.append(
            "POSITION(LOWER(CAST(:search AS text)) IN "
            "LOWER(ticket_code || ' ' || title || ' ' || description)) > 0"
        )
        params["search"] = filters.search

    if filters.statuses is not None:
        if filters.statuses:
            clauses.append("status::text IN :statuses")
            params["statuses"] = list(filters.statuses)
            expanding.append("statuses")
        else:
            clauses.append("FALSE")

    if filters.priorities is not None:
        if filters.priorities:
            clauses.append("priority::text IN :priorities")
            params["priorities"] = list(filters.priorities)
            expanding.append("priorities")
        else:
            clauses.append("FALSE")

    if filters.category_id is not None:
        clauses.append("category_id = :category_id")
        params["category_id"] = filters.category_id

    if filters.requester_id is not None:
        clauses.append("requester_id = CAST(:requester_id AS uuid)")
        params["requester_id"] = str(filters.requester_id)

    if filters.assigned_agent_id is not None:
        clauses.append("assigned_agent_id = CAST(:assigned_agent_id AS uuid)")
        params["assigned_agent_id"] = str(filters.assigned_agent_id)

    if filters.unassigned is True:
        clauses.append("assigned_agent_id IS NULL")
    elif filters.unassigned is False:
        clauses.append("assigned_agent_id IS NOT NULL")

    if filters.unassigned_or_agent_id is not None:
        clauses.append(
            "(assigned_agent_id IS NULL OR "
            "assigned_agent_id = CAST(:unassigned_or_agent_id AS uuid))"
        )
        params["unassigned_or_agent_id"] = str(filters.unassigned_or_agent_id)

    if filters.date_from is not None:
        clauses.append("created_at >= :date_from")
        params["date_from"] = filters.date_from

    if filters.date_to is not None:
        clauses.append("created_at <= :date_to")
        params["date_to"] = filters.date_to

    if filters.due_before is not None:
        clauses.append("due_at IS NOT NULL AND due_at < :due_before")
        params["due_before"] = filters.due_before

    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    return TicketFilterSQL(
        where=where, params=params, expanding=tuple(expanding)
    )


def _bind_expanding(stmt: Any, names: tuple[str, ...]) -> Any:
    if names:
        stmt = stmt.bindparams(
            *(bindparam(name, expanding=True) for name in names)
        )
    return stmt


class SqlUserRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: UUID) -> User | None:
        row = (
            self.db.execute(
                text(
                    f"SELECT {_USER_COLUMNS} FROM users "
                    "WHERE id = CAST(:user_id AS uuid) LIMIT 1"
                ),
                {"user_id": str(user_id)},
            )
            .mappings()
            .first()
        )
        return user_from_row(row) if row else None

    def list(
        self,
        *,
        role: str | None = None,
        is_active: bool | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[User]:
        clauses: list[str] = []
        params: dict[str, Any] = {}
        if role is not None:
            clauses.append("role::text = :role")
            params["role"] = role
        if is_active is not None:
            clauses.append("is_active = :is_active")
            params["is_active"] = bool(is_active)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        total = int(
            self.db.execute(
                text(f"SELECT COUNT(*) FROM users{where}"), params
            ).scalar_one()
        )
        params.update(
            limit=page_size, offset=(page - 1) * page_size
        )
        rows = (
            self.db.execute(
                text(
                    f"SELECT {_USER_COLUMNS} FROM users{where} "
                    "ORDER BY created_at DESC, id DESC "
                    "LIMIT :limit OFFSET :offset"
                ),
                params,
            )
            .mappings()
            .all()
        )
        return Page(
            items=[user_from_row(row) for row in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    def list_support_staff(self) -> list[User]:
        rows = (
            self.db.execute(
                text(
                    f"SELECT {_USER_COLUMNS} FROM users "
                    "WHERE is_active = TRUE "
                    "AND role::text IN ('agent', 'admin') "
                    "ORDER BY full_name ASC"
                )
            )
            .mappings()
            .all()
        )
        return [user_from_row(row) for row in rows]

    def save(self, user: User) -> User:
        row = (
            self.db.execute(
                text(
                    f"""
                    UPDATE users SET
                        full_name = :full_name,
                        email = :email,
                        password_hash = :password_hash,
                        role = CAST(:role AS user_role),
                        department = :department,
                        is_active = :is_active,
                        updated_at = :updated_at
                    WHERE id = CAST(:id AS uuid)
                    RETURNING {_USER_COLUMNS}
                    """
                ),
                {
                    "id": str(user.id),
                    "full_name": user.full_name,
                    "email": user.email,
                    "password_hash": user.password_hash,
                    "role": user.role,
                    "department": user.department,
                    "is_active": user.is_active,
                    "updated_at": user.updated_at,
                },
            )
            .mappings()
            .one()
        )
        return user_from_row(row)


class SqlCategoryRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, category_id: int) -> Category | None:
        row = (
            self.db.execute(
                text(
                    f"SELECT {_CATEGORY_COLUMNS} FROM categories "
                    "WHERE id = :category_id LIMIT 1"
                ),
                {"category_id": category_id},
            )
            .mappings()
            .first()
        )
        return category_from_row(row) if row else None

    def get_by_name(self, name: str) -> Category | None:
        row = (
            self.db.execute(
                text(
                    f"SELECT {_CATEGORY_COLUMNS} FROM categories "
                    "WHERE LOWER(name) = LOWER(CAST(:name AS text)) LIMIT 1"
                ),
                {"name": name},
            )
            .mappings()
            .first()
        )
        return category_from_row(row) if row else None

    def list(self, *, active_only: bool = False) -> list[Category]:
        where = " WHERE is_active = TRUE" if active_only else ""
        rows = (
            self.db.execute(
                text(
                    f"SELECT {_CATEGORY_COLUMNS} FROM categories{where} "
                    "ORDER BY LOWER(name) ASC, id ASC"
                )
            )
            .mappings()
            .all()
        )
        return [category_from_row(row) for row in rows]

    def create(self, category: Category) -> Category:
        row = (
            self.db.execute(
                text(
                    f"""
                    INSERT INTO categories (name, description, is_active, created_at)
                    VALUES (:name, :description, :is_active, :created_at)
                    RETURNING {_CATEGORY_COLUMNS}
                    """
                ),
                {
                    "name": category.name,
                    "description": category.description,
                    "is_active": category.is_active,
                    "created_at": category.created_at,
                },
            )
            .mappings()
            .one()
        )
        return category_from_row(row)

    def save(self, category: Category) -> Category:
        row = (
            self.db.execute(
                text(
                    f"""
                    UPDATE categories SET
                        name = :name,
                        description = :description,
                        is_active = :is_active
                    WHERE id = :id
                    RETURNING {_CATEGORY_COLUMNS}
                    """
                ),
                {
                    "id": category.id,
                    "name": category.name,
                    "description": category.description,
                    "is_active": category.is_active,
                },
            )
            .mappings()
            .one()
        )
        return category_from_row(row)


class SqlSlaPolicyRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_priority(self, priority: str) -> SlaPolicy | None:
        row = (
            self.db.execute(
                text(
                    f"SELECT {_SLA_POLICY_COLUMNS} FROM sla_policies "
                    "WHERE priority::text = :priority LIMIT 1"
                ),
                {"priority": priority},
            )
            .mappings()
            .first()
        )
        return sla_policy_from_row(row) if row else None

    def list(self) -> list[SlaPolicy]:
        rows = (
            self.db.execute(
                text(
                    f"SELECT {_SLA_POLICY_COLUMNS} FROM sla_policies "
                    "ORDER BY id ASC"
                )
            )
            .mappings()
            .all()
        )
        return [sla_policy_from_row(row) for row in rows]

    def create(self, policy: SlaPolicy) -> SlaPolicy:
        row = (
            self.db.execute(
                text(
                    f"""
                    INSERT INTO sla_policies (
                        priority, first_response_minutes,
                        resolution_minutes, updated_at
                    )
                    VALUES (
                        CAST(:priority AS ticket_priority),
                        :first_response_minutes,
                        :resolution_minutes,
                        :updated_at
                    )
                    RETURNING {_SLA_POLICY_COLUMNS}
                    """
                ),
                {
                    "priority": policy.priority,
                    "first_response_minutes": policy.first_response_minutes,
                    "resolution_minutes": policy.resolution_minutes,
                    "updated_at": policy.updated_at,
                },
            )
            .mappings()
            .one()
        )
        return sla_policy_from_row(row)

    def save(self, policy: SlaPolicy) -> SlaPolicy:
        row = (
            self.db.execute(
                text(
                    f"""
                    UPDATE sla_policies SET
                        first_response_minutes = :first_response_minutes,
                        resolution_minutes = :resolution_minutes,
                        updated_at = :updated_at
                    WHERE priority::text = :priority
                    RETURNING {_SLA_POLICY_COLUMNS}
                    """
                ),
                {
                    "priority": policy.priority,
                    "first_response_minutes": policy.first_response_minutes,
                    "resolution_minutes": policy.resolution_minutes,
                    "updated_at": policy.updated_at,
                },
            )
            .mappings()
            .one()
        )
        return sla_policy_from_row(row)


class SqlTicketRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, ticket_id: UUID) -> Ticket | None:
        row = (
            self.db.execute(
                text(
                    f"SELECT {_TICKET_COLUMNS} FROM tickets "
                    "WHERE id = CAST(:ticket_id AS uuid) LIMIT 1"
                ),
                {"ticket_id": str(ticket_id)},
            )
            .mappings()
            .first()
        )
        return ticket_from_row(row) if row else None

    @staticmethod
    def _ticket_params(ticket: Ticket) -> dict[str, Any]:
        return {
            "id": str(ticket.id),
            "title": ticket.title,
            "description": ticket.description,
            "status": ticket.status,
            "priority": ticket.priority,
            "category_id": ticket.category_id,
            "requester_id": str(ticket.requester_id),
            "assigned_agent_id": (
                str(ticket.assigned_agent_id)
                if ticket.assigned_agent_id is not None
                else None
            ),
            "first_responded_at": ticket.first_responded_at,
            "resolved_at": ticket.resolved_at,
            "closed_at": ticket.closed_at,
            "due_at": ticket.due_at,
            "satisfaction_rating": ticket.satisfaction_rating,
            "satisfaction_feedback": ticket.satisfaction_feedback,
            "created_at": ticket.created_at,
            "updated_at": ticket.updated_at,
        }

    def create(self, ticket: Ticket) -> Ticket:
        row = (
            self.db.execute(
                text(
                    f"""
                    INSERT INTO tickets (
                        title, description, status, priority, category_id,
                        requester_id, assigned_agent_id, first_responded_at,
                        resolved_at, closed_at, due_at, satisfaction_rating,
                        satisfaction_feedback, created_at, updated_at
                    )
                    VALUES (
                        :title, :description,
                        CAST(:status AS ticket_status),
                        CAST(:priority AS ticket_priority),
                        :category_id,
                        CAST(:requester_id AS uuid),
                        CAST(:assigned_agent_id AS uuid),
                        :first_responded_at, :resolved_at, :closed_at,
                        :due_at, :satisfaction_rating, :satisfaction_feedback,
                        :created_at, :updated_at
                    )
                    RETURNING {_TICKET_COLUMNS}
                    """
                ),
                self._ticket_params(ticket),
            )
            .mappings()
            .one()
        )
        return ticket_from_row(row)

    def save(self, ticket: Ticket) -> Ticket:
        row = (
            self.db.execute(
                text(
                    f"""
                    UPDATE tickets SET
                        title = :title,
                        description = :description,
                        status = CAST(:status AS ticket_status),
                        priority = CAST(:priority AS ticket_priority),
                        category_id = :category_id,
                        assigned_agent_id = CAST(:assigned_agent_id AS uuid),
                        first_responded_at = :first_responded_at,
                        resolved_at = :resolved_at,
                        closed_at = :closed_at,
                        due_at = :due_at,
                        satisfaction_rating = :satisfaction_rating,
                        satisfaction_feedback = :satisfaction_feedback,
                        updated_at = :updated_at
                    WHERE id = CAST(:id AS uuid)
                    RETURNING {_TICKET_COLUMNS}
                    """
                ),
                self._ticket_params(ticket),
            )
            .mappings()
            .one()
        )
        return ticket_from_row(row)

    def list(
        self,
        filters: TicketFilters,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[Ticket]:
        query = build_ticket_filter_clause(filters)
        count_stmt = _bind_expanding(
            text(f"SELECT COUNT(*) FROM tickets{query.where}"),
            query.expanding,
        )
        total = int(
            self.db.execute(count_stmt, query.params).scalar_one()
        )
        params = dict(query.params)
        params.update(limit=page_size, offset=(page - 1) * page_size)
        list_stmt = _bind_expanding(
            text(
                f"SELECT {_TICKET_COLUMNS} FROM tickets{query.where} "
                "ORDER BY created_at DESC, ticket_code DESC "
                "LIMIT :limit OFFSET :offset"
            ),
            query.expanding,
        )
        rows = (
            self.db.execute(list_stmt, params).mappings().all()
        )
        return Page(
            items=[ticket_from_row(row) for row in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    def count(self, filters: TicketFilters) -> int:
        query = build_ticket_filter_clause(filters)
        stmt = _bind_expanding(
            text(f"SELECT COUNT(*) FROM tickets{query.where}"),
            query.expanding,
        )
        return int(self.db.execute(stmt, query.params).scalar_one())

    def list_resolved_before(self, cutoff: datetime) -> list[Ticket]:
        rows = (
            self.db.execute(
                text(
                    f"SELECT {_TICKET_COLUMNS} FROM tickets "
                    "WHERE status::text = 'resolved' "
                    "AND resolved_at IS NOT NULL "
                    "AND resolved_at <= :cutoff "
                    "ORDER BY resolved_at ASC, ticket_code ASC"
                ),
                {"cutoff": cutoff},
            )
            .mappings()
            .all()
        )
        return [ticket_from_row(row) for row in rows]


class SqlHistoryRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, entry: TicketHistory) -> TicketHistory:
        row = (
            self.db.execute(
                text(
                    f"""
                    INSERT INTO ticket_history (
                        ticket_id, changed_by, field_changed,
                        old_value, new_value, created_at
                    )
                    VALUES (
                        CAST(:ticket_id AS uuid),
                        CAST(:changed_by AS uuid),
                        :field_changed, :old_value, :new_value, :created_at
                    )
                    RETURNING {_HISTORY_COLUMNS}
                    """
                ),
                {
                    "ticket_id": str(entry.ticket_id),
                    "changed_by": str(entry.changed_by),
                    "field_changed": entry.field_changed,
                    "old_value": entry.old_value,
                    "new_value": entry.new_value,
                    "created_at": entry.created_at,
                },
            )
            .mappings()
            .one()
        )
        return history_from_row(row)

    def list_by_ticket(
        self,
        ticket_id: UUID,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[TicketHistory]:
        params = {"ticket_id": str(ticket_id)}
        total = int(
            self.db.execute(
                text(
                    "SELECT COUNT(*) FROM ticket_history "
                    "WHERE ticket_id = CAST(:ticket_id AS uuid)"
                ),
                params,
            ).scalar_one()
        )
        params.update(limit=page_size, offset=(page - 1) * page_size)
        rows = (
            self.db.execute(
                text(
                    f"SELECT {_HISTORY_COLUMNS} FROM ticket_history "
                    "WHERE ticket_id = CAST(:ticket_id AS uuid) "
                    "ORDER BY created_at DESC, id DESC "
                    "LIMIT :limit OFFSET :offset"
                ),
                params,
            )
            .mappings()
            .all()
        )
        return Page(
            items=[history_from_row(row) for row in rows],
            total=total,
            page=page,
            page_size=page_size,
        )


class SqlNotificationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, notification_id: UUID) -> Notification | None:
        row = (
            self.db.execute(
                text(
                    f"SELECT {_NOTIFICATION_COLUMNS} FROM notifications "
                    "WHERE id = CAST(:notification_id AS uuid) LIMIT 1"
                ),
                {"notification_id": str(notification_id)},
            )
            .mappings()
            .first()
        )
        return notification_from_row(row) if row else None

    def create(self, notification: Notification) -> Notification:
        row = (
            self.db.execute(
                text(
                    f"""
                    INSERT INTO notifications (
                        user_id, ticket_id, title, message, is_read, created_at
                    )
                    VALUES (
                        CAST(:user_id AS uuid),
                        CAST(:ticket_id AS uuid),
                        :title, :message, :is_read, :created_at
                    )
                    RETURNING {_NOTIFICATION_COLUMNS}
                    """
                ),
                {
                    "user_id": str(notification.user_id),
                    "ticket_id": (
                        str(notification.ticket_id)
                        if notification.ticket_id is not None
                        else None
                    ),
                    "title": notification.title,
                    "message": notification.message,
                    "is_read": notification.is_read,
                    "created_at": notification.created_at,
                },
            )
            .mappings()
            .one()
        )
        return notification_from_row(row)

    def save(self, notification: Notification) -> Notification:
        row = (
            self.db.execute(
                text(
                    f"""
                    UPDATE notifications SET
                        title = :title,
                        message = :message,
                        is_read = :is_read
                    WHERE id = CAST(:id AS uuid)
                    RETURNING {_NOTIFICATION_COLUMNS}
                    """
                ),
                {
                    "id": str(notification.id),
                    "title": notification.title,
                    "message": notification.message,
                    "is_read": notification.is_read,
                },
            )
            .mappings()
            .one()
        )
        return notification_from_row(row)

    def list_for_user(
        self,
        user_id: UUID,
        *,
        unread_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[Notification]:
        clauses = ["user_id = CAST(:user_id AS uuid)"]
        if unread_only:
            clauses.append("is_read = FALSE")
        where = " AND ".join(clauses)
        params: dict[str, Any] = {"user_id": str(user_id)}
        total = int(
            self.db.execute(
                text(f"SELECT COUNT(*) FROM notifications WHERE {where}"),
                params,
            ).scalar_one()
        )
        params.update(limit=page_size, offset=(page - 1) * page_size)
        rows = (
            self.db.execute(
                text(
                    f"SELECT {_NOTIFICATION_COLUMNS} FROM notifications "
                    f"WHERE {where} "
                    "ORDER BY created_at DESC, id DESC "
                    "LIMIT :limit OFFSET :offset"
                ),
                params,
            )
            .mappings()
            .all()
        )
        return Page(
            items=[notification_from_row(row) for row in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    def unread_count(self, user_id: UUID) -> int:
        return int(
            self.db.execute(
                text(
                    "SELECT COUNT(*) FROM notifications "
                    "WHERE user_id = CAST(:user_id AS uuid) "
                    "AND is_read = FALSE"
                ),
                {"user_id": str(user_id)},
            ).scalar_one()
        )

    def mark_all_read(self, user_id: UUID) -> int:
        result = self.db.execute(
            text(
                "UPDATE notifications SET is_read = TRUE "
                "WHERE user_id = CAST(:user_id AS uuid) "
                "AND is_read = FALSE"
            ),
            {"user_id": str(user_id)},
        )
        return int(result.rowcount or 0)


class SqlCommentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, comment_id: UUID) -> TicketComment | None:
        row = (
            self.db.execute(
                text(
                    f"SELECT {_COMMENT_COLUMNS} FROM ticket_comments "
                    "WHERE id = CAST(:comment_id AS uuid) LIMIT 1"
                ),
                {"comment_id": str(comment_id)},
            )
            .mappings()
            .first()
        )
        return comment_from_row(row) if row else None

    def create(self, comment: TicketComment) -> TicketComment:
        row = (
            self.db.execute(
                text(
                    f"""
                    INSERT INTO ticket_comments (
                        ticket_id, author_id, body, is_internal,
                        created_at, updated_at
                    )
                    VALUES (
                        CAST(:ticket_id AS uuid),
                        CAST(:author_id AS uuid),
                        :body, :is_internal, :created_at, :updated_at
                    )
                    RETURNING {_COMMENT_COLUMNS}
                    """
                ),
                {
                    "ticket_id": str(comment.ticket_id),
                    "author_id": str(comment.author_id),
                    "body": comment.body,
                    "is_internal": comment.is_internal,
                    "created_at": comment.created_at,
                    "updated_at": comment.updated_at,
                },
            )
            .mappings()
            .one()
        )
        return comment_from_row(row)

    def list_by_ticket(
        self,
        ticket_id: UUID,
        *,
        include_internal: bool,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[TicketComment]:
        clauses = ["ticket_id = CAST(:ticket_id AS uuid)"]
        if not include_internal:
            clauses.append("is_internal = FALSE")
        where = " AND ".join(clauses)
        params: dict[str, Any] = {"ticket_id": str(ticket_id)}
        total = int(
            self.db.execute(
                text(f"SELECT COUNT(*) FROM ticket_comments WHERE {where}"),
                params,
            ).scalar_one()
        )
        params.update(limit=page_size, offset=(page - 1) * page_size)
        rows = (
            self.db.execute(
                text(
                    f"SELECT {_COMMENT_COLUMNS} FROM ticket_comments "
                    f"WHERE {where} "
                    "ORDER BY created_at ASC, id ASC "
                    "LIMIT :limit OFFSET :offset"
                ),
                params,
            )
            .mappings()
            .all()
        )
        return Page(
            items=[comment_from_row(row) for row in rows],
            total=total,
            page=page,
            page_size=page_size,
        )


class SqlAttachmentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, attachment_id: UUID) -> TicketAttachment | None:
        row = (
            self.db.execute(
                text(
                    f"SELECT {_ATTACHMENT_COLUMNS} FROM ticket_attachments "
                    "WHERE id = CAST(:attachment_id AS uuid) LIMIT 1"
                ),
                {"attachment_id": str(attachment_id)},
            )
            .mappings()
            .first()
        )
        return attachment_from_row(row) if row else None

    def create(self, attachment: TicketAttachment) -> TicketAttachment:
        row = (
            self.db.execute(
                text(
                    f"""
                    INSERT INTO ticket_attachments (
                        ticket_id, comment_id, uploaded_by, file_name,
                        file_url, mime_type, file_size_bytes, created_at
                    )
                    VALUES (
                        CAST(:ticket_id AS uuid),
                        CAST(:comment_id AS uuid),
                        CAST(:uploaded_by AS uuid),
                        :file_name, :file_url, :mime_type,
                        :file_size_bytes, :created_at
                    )
                    RETURNING {_ATTACHMENT_COLUMNS}
                    """
                ),
                {
                    "ticket_id": str(attachment.ticket_id),
                    "comment_id": (
                        str(attachment.comment_id)
                        if attachment.comment_id is not None
                        else None
                    ),
                    "uploaded_by": str(attachment.uploaded_by),
                    "file_name": attachment.file_name,
                    "file_url": attachment.file_url,
                    "mime_type": attachment.mime_type,
                    "file_size_bytes": attachment.file_size_bytes,
                    "created_at": attachment.created_at,
                },
            )
            .mappings()
            .one()
        )
        return attachment_from_row(row)

    def list_for_ticket(
        self,
        ticket_id: UUID,
        *,
        include_internal_comments: bool,
    ) -> list[TicketAttachment]:
        internal_filter = ""
        if not include_internal_comments:
            internal_filter = (
                " AND (a.comment_id IS NULL OR c.is_internal = FALSE)"
            )
        rows = (
            self.db.execute(
                text(
                    f"""
                    SELECT
                        a.id, a.ticket_id, a.comment_id, a.uploaded_by,
                        a.file_name, a.file_url, a.mime_type,
                        a.file_size_bytes, a.created_at
                    FROM ticket_attachments a
                    LEFT JOIN ticket_comments c ON c.id = a.comment_id
                    WHERE a.ticket_id = CAST(:ticket_id AS uuid)
                    {internal_filter}
                    ORDER BY a.created_at ASC, a.id ASC
                    """
                ),
                {"ticket_id": str(ticket_id)},
            )
            .mappings()
            .all()
        )
        return [attachment_from_row(row) for row in rows]


class SqlReportRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def _date_clauses(
        date_from: datetime | None,
        date_to: datetime | None,
        column: str = "t.created_at",
    ) -> tuple[list[str], dict[str, Any]]:
        clauses: list[str] = []
        params: dict[str, Any] = {}
        if date_from is not None:
            clauses.append(f"{column} >= :date_from")
            params["date_from"] = date_from
        if date_to is not None:
            clauses.append(f"{column} <= :date_to")
            params["date_to"] = date_to
        return clauses, params

    def status_counts_for_requester(
        self, requester_id: UUID
    ) -> dict[str, int]:
        rows = (
            self.db.execute(
                text(
                    """
                    SELECT status::text AS status, COUNT(*) AS count
                    FROM tickets
                    WHERE requester_id = CAST(:requester_id AS uuid)
                    GROUP BY status
                    """
                ),
                {"requester_id": str(requester_id)},
            )
            .mappings()
            .all()
        )
        return {row["status"]: int(row["count"]) for row in rows}

    def count_first_response_breached(
        self,
        now: datetime,
        statuses: tuple[str, ...],
    ) -> int:
        if not statuses:
            return 0
        stmt = _bind_expanding(
            text(
                """
                SELECT COUNT(*)
                FROM tickets t
                JOIN sla_policies p ON p.priority = t.priority
                WHERE t.status::text IN :statuses
                  AND t.first_responded_at IS NULL
                  AND t.created_at
                      + (p.first_response_minutes * INTERVAL '1 minute')
                      < :now
                """
            ),
            ("statuses",),
        )
        return int(
            self.db.execute(
                stmt, {"statuses": list(statuses), "now": now}
            ).scalar_one()
        )

    def volume_by_category(
        self,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> list[CategoryVolumeRow]:
        clauses, params = self._date_clauses(date_from, date_to)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = (
            self.db.execute(
                text(
                    f"""
                    SELECT
                        t.category_id AS category_id,
                        c.name AS category_name,
                        COUNT(*) AS count
                    FROM tickets t
                    LEFT JOIN categories c ON c.id = t.category_id
                    {where}
                    GROUP BY t.category_id, c.name
                    ORDER BY
                        LOWER(COALESCE(c.name, '')) ASC,
                        COALESCE(t.category_id, 0) ASC
                    """
                ),
                params,
            )
            .mappings()
            .all()
        )
        return [
            CategoryVolumeRow(
                category_id=row["category_id"],
                category_name=row["category_name"],
                count=int(row["count"]),
            )
            for row in rows
        ]

    def volume_by_priority(
        self,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> list[PriorityVolumeRow]:
        clauses, params = self._date_clauses(date_from, date_to)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = (
            self.db.execute(
                text(
                    f"""
                    SELECT priority::text AS priority, COUNT(*) AS count
                    FROM tickets t
                    {where}
                    GROUP BY priority
                    ORDER BY array_position(
                        ARRAY['low', 'medium', 'high', 'critical'],
                        priority::text
                    )
                    """
                ),
                params,
            )
            .mappings()
            .all()
        )
        return [
            PriorityVolumeRow(
                priority=row["priority"], count=int(row["count"])
            )
            for row in rows
        ]

    def average_times(
        self,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> TimeMetrics:
        clauses, params = self._date_clauses(date_from, date_to)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        row = (
            self.db.execute(
                text(
                    f"""
                    SELECT
                        AVG(
                            EXTRACT(EPOCH FROM (
                                first_responded_at - created_at
                            )) / 60.0
                        ) FILTER (
                            WHERE first_responded_at IS NOT NULL
                        ) AS avg_first_response_minutes,
                        AVG(
                            EXTRACT(EPOCH FROM (
                                resolved_at - created_at
                            )) / 60.0
                        ) FILTER (
                            WHERE resolved_at IS NOT NULL
                        ) AS avg_resolution_minutes
                    FROM tickets t
                    {where}
                    """
                ),
                params,
            )
            .mappings()
            .one()
        )
        avg_first = row["avg_first_response_minutes"]
        avg_resolution = row["avg_resolution_minutes"]
        return TimeMetrics(
            average_first_response_minutes=(
                float(avg_first) if avg_first is not None else None
            ),
            average_resolution_minutes=(
                float(avg_resolution) if avg_resolution is not None else None
            ),
        )

    def resolved_per_agent(
        self,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> list[AgentResolutionRow]:
        clauses = [
            "t.resolved_at IS NOT NULL",
            "t.assigned_agent_id IS NOT NULL",
        ]
        params: dict[str, Any] = {}
        date_clauses, date_params = self._date_clauses(
            date_from, date_to, column="t.resolved_at"
        )
        clauses.extend(date_clauses)
        params.update(date_params)
        where = " AND ".join(clauses)
        rows = (
            self.db.execute(
                text(
                    f"""
                    SELECT
                        t.assigned_agent_id AS agent_id,
                        u.full_name AS agent_name,
                        COUNT(*) AS resolved_count
                    FROM tickets t
                    JOIN users u ON u.id = t.assigned_agent_id
                    WHERE {where}
                    GROUP BY t.assigned_agent_id, u.full_name
                    ORDER BY COUNT(*) DESC, LOWER(u.full_name) ASC
                    """
                ),
                params,
            )
            .mappings()
            .all()
        )
        return [
            AgentResolutionRow(
                agent_id=_as_uuid(row["agent_id"]),
                agent_name=row["agent_name"],
                resolved_count=int(row["resolved_count"]),
            )
            for row in rows
        ]


class TicketLifecycleRepositories:
    """Repository bundle used by the ticket lifecycle services."""

    def __init__(self, db: Session) -> None:
        self.users = SqlUserRepository(db)
        self.categories = SqlCategoryRepository(db)
        self.sla_policies = SqlSlaPolicyRepository(db)
        self.tickets = SqlTicketRepository(db)
        self.comments = SqlCommentRepository(db)
        self.attachments = SqlAttachmentRepository(db)
        self.history = SqlHistoryRepository(db)
        self.notifications = SqlNotificationRepository(db)
        self.reports = SqlReportRepository(db)
