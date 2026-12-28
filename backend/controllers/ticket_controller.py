"""HTTP controller for ticket lifecycle endpoints.

Controllers adapt request data to service-layer calls, own the session
transaction boundary (commit on success, rollback on failure), and translate
domain errors into HTTP status codes. Business rules remain in ``services``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, Iterable, TypeVar
from uuid import UUID

from repositories.ticket_lifecycle_repositories import (
    TicketLifecycleRepositories,
)
from services.contracts import Page
from services.entities import Ticket, TicketHistory, User
from services.errors import (
    ConfigurationError,
    ConflictError,
    InvalidTransition,
    NotFoundError,
    PermissionDenied,
    ServiceError,
    ValidationError,
)
from services.permissions import require_admin
from services.tickets import TicketService

T = TypeVar("T")


def service_error_to_http(err: ServiceError) -> tuple[int, str]:
    """Map a domain exception to an HTTP status code and detail message."""
    if isinstance(err, ValidationError):
        return 400, str(err)
    if isinstance(err, PermissionDenied):
        return 403, str(err)
    if isinstance(err, NotFoundError):
        return 404, str(err)
    if isinstance(err, (InvalidTransition, ConflictError)):
        return 409, str(err)
    if isinstance(err, ConfigurationError):
        return 500, str(err)
    return 500, str(err)


def _raise_http(err: ServiceError) -> None:
    from fastapi import HTTPException

    status_code, detail = service_error_to_http(err)
    raise HTTPException(status_code=status_code, detail=detail)


def build_repositories(db: Any) -> TicketLifecycleRepositories:
    return TicketLifecycleRepositories(db)


def build_service(db: Any) -> TicketService:
    return TicketService(build_repositories(db))


def _write(db: Any, callback: Callable[[], T]) -> T:
    try:
        result = callback()
        db.commit()
        return result
    except ServiceError as err:
        db.rollback()
        _raise_http(err)
        raise
    except Exception:
        db.rollback()
        raise


def _read(db: Any, callback: Callable[[], T]) -> T:
    try:
        return callback()
    except ServiceError as err:
        db.rollback()
        _raise_http(err)
        raise


def _coerce_uuid(value: UUID | str, field_name: str) -> UUID:
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValidationError(f"{field_name} must be a valid UUID") from exc


def _coerce_optional_uuid(
    value: UUID | str | None, field_name: str
) -> UUID | None:
    if value is None:
        return None
    return _coerce_uuid(value, field_name)


def actor_from_current_user(current_user: User | dict[str, Any]) -> User:
    """Convert the auth dependency payload into a service-layer User entity."""
    if isinstance(current_user, User):
        return current_user
    try:
        user_id = UUID(str(current_user["id"]))
    except (KeyError, ValueError, TypeError) as exc:
        raise ValidationError("Authenticated user has an invalid id") from exc
    return User(
        id=user_id,
        full_name=str(current_user.get("full_name") or ""),
        email=str(current_user.get("email") or ""),
        role=str(current_user.get("role") or ""),
        department=current_user.get("department"),
        is_active=bool(current_user.get("is_active", True)),
    )


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _serialize_uuid(value: UUID | None) -> str | None:
    return str(value) if value is not None else None


def serialize_ticket(
    ticket: Ticket,
    *,
    requester_name: str | None = None,
    assigned_agent_name: str | None = None,
    category_name: str | None = None,
) -> dict[str, Any]:
    return {
        "id": str(ticket.id),
        "ticket_code": ticket.ticket_code,
        "title": ticket.title,
        "description": ticket.description,
        "status": ticket.status,
        "priority": ticket.priority,
        "category_id": ticket.category_id,
        "category_name": category_name,
        "requester_id": str(ticket.requester_id),
        "requester_name": requester_name,
        "assigned_agent_id": _serialize_uuid(ticket.assigned_agent_id),
        "assigned_agent_name": assigned_agent_name,
        "first_responded_at": _iso(ticket.first_responded_at),
        "resolved_at": _iso(ticket.resolved_at),
        "closed_at": _iso(ticket.closed_at),
        "due_at": _iso(ticket.due_at),
        "satisfaction_rating": ticket.satisfaction_rating,
        "satisfaction_feedback": ticket.satisfaction_feedback,
        "created_at": _iso(ticket.created_at),
        "updated_at": _iso(ticket.updated_at),
    }


def serialize_history(
    entry: TicketHistory, *, changed_by_name: str | None = None
) -> dict[str, Any]:
    return {
        "id": str(entry.id),
        "ticket_id": str(entry.ticket_id),
        "changed_by": str(entry.changed_by),
        "changed_by_name": changed_by_name,
        "field_changed": entry.field_changed,
        "old_value": entry.old_value,
        "new_value": entry.new_value,
        "created_at": _iso(entry.created_at),
    }


def serialize_page(
    page: Page,
    serializer: Callable[[Any], dict[str, Any]],
) -> dict[str, Any]:
    return {
        "items": [serializer(item) for item in page.items],
        "total": page.total,
        "page": page.page,
        "page_size": page.page_size,
        "total_pages": page.total_pages,
        "has_next": page.has_next,
        "has_previous": page.has_previous,
    }


def ticket_metadata(
    db: Any, tickets: Iterable[Ticket]
) -> tuple[dict[UUID, str], dict[int, str]]:
    """Return user-id -> full_name and category-id -> name lookup maps."""
    tickets = list(tickets)
    user_ids: set[UUID] = set()
    category_ids: set[int] = set()
    for ticket in tickets:
        if ticket.requester_id is not None:
            user_ids.add(ticket.requester_id)
        if ticket.assigned_agent_id is not None:
            user_ids.add(ticket.assigned_agent_id)
        if ticket.category_id is not None:
            category_ids.add(ticket.category_id)

    repos = build_repositories(db)
    users: dict[UUID, str] = {}
    for user_id in user_ids:
        user = repos.users.get_by_id(user_id)
        if user is not None:
            users[user_id] = user.full_name
    categories: dict[int, str] = {}
    for category_id in category_ids:
        category = repos.categories.get_by_id(category_id)
        if category is not None:
            categories[category_id] = category.name
    return users, categories


def serialize_tickets(db: Any, tickets: Iterable[Ticket]) -> list[dict[str, Any]]:
    tickets = list(tickets)
    users, categories = ticket_metadata(db, tickets)
    return [
        serialize_ticket(
            ticket,
            requester_name=users.get(ticket.requester_id),
            assigned_agent_name=(
                users.get(ticket.assigned_agent_id)
                if ticket.assigned_agent_id is not None
                else None
            ),
            category_name=(
                categories.get(ticket.category_id)
                if ticket.category_id is not None
                else None
            ),
        )
        for ticket in tickets
    ]


def serialize_ticket_with_metadata(db: Any, ticket: Ticket) -> dict[str, Any]:
    return serialize_tickets(db, [ticket])[0]


class TicketController:
    @staticmethod
    def create_ticket(
        db: Any,
        current_user: User | dict[str, Any],
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            service = build_service(db)
            ticket = service.create_ticket(
                actor,
                payload.get("title"),
                payload.get("description"),
                payload.get("category_id"),
                priority=payload.get("priority"),
            )
            return serialize_ticket_with_metadata(db, ticket)

        return _write(db, action)

    @staticmethod
    def list_tickets(
        db: Any,
        current_user: User | dict[str, Any],
        *,
        search: str | None = None,
        status: str | None = None,
        priority: str | None = None,
        category_id: int | None = None,
        assigned_agent_id: UUID | str | None = None,
        unassigned_only: bool = False,
        overdue_only: bool = False,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            service = build_service(db)
            result = service.list_tickets(
                actor,
                search=search,
                status=status,
                priority=priority,
                category_id=category_id,
                assigned_agent_id=_coerce_optional_uuid(
                    assigned_agent_id, "assigned_agent_id"
                ),
                unassigned_only=unassigned_only,
                overdue_only=overdue_only,
                date_from=date_from,
                date_to=date_to,
                page=page,
                page_size=page_size,
            )
            users, categories = ticket_metadata(db, result.items)
            return {
                "items": [
                    serialize_ticket(
                        ticket,
                        requester_name=users.get(ticket.requester_id),
                        assigned_agent_name=(
                            users.get(ticket.assigned_agent_id)
                            if ticket.assigned_agent_id is not None
                            else None
                        ),
                        category_name=(
                            categories.get(ticket.category_id)
                            if ticket.category_id is not None
                            else None
                        ),
                    )
                    for ticket in result.items
                ],
                "total": result.total,
                "page": result.page,
                "page_size": result.page_size,
                "total_pages": result.total_pages,
                "has_next": result.has_next,
                "has_previous": result.has_previous,
            }

        return _read(db, action)

    @staticmethod
    def get_ticket(
        db: Any,
        current_user: User | dict[str, Any],
        ticket_id: UUID | str,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            service = build_service(db)
            ticket = service.get_ticket(
                actor, _coerce_uuid(ticket_id, "ticket_id")
            )
            return serialize_ticket_with_metadata(db, ticket)

        return _read(db, action)

    @staticmethod
    def get_ticket_actions(
        db: Any,
        current_user: User | dict[str, Any],
        ticket_id: UUID | str,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            service = build_service(db)
            clean_id = _coerce_uuid(ticket_id, "ticket_id")
            actions = service.get_available_actions(actor, clean_id)
            return {"ticket_id": str(clean_id), "actions": actions}

        return _read(db, action)

    @staticmethod
    def get_ticket_history(
        db: Any,
        current_user: User | dict[str, Any],
        ticket_id: UUID | str,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            service = build_service(db)
            result = service.history.list_for_ticket(
                actor,
                _coerce_uuid(ticket_id, "ticket_id"),
                page=page,
                page_size=page_size,
            )
            repos = build_repositories(db)
            names: dict[UUID, str] = {}
            for entry in result.items:
                if entry.changed_by not in names:
                    user = repos.users.get_by_id(entry.changed_by)
                    names[entry.changed_by] = (
                        user.full_name if user is not None else "Unknown user"
                    )
            return serialize_page(
                result,
                lambda entry: serialize_history(
                    entry, changed_by_name=names.get(entry.changed_by)
                ),
            )

        return _read(db, action)

    @staticmethod
    def update_ticket(
        db: Any,
        current_user: User | dict[str, Any],
        ticket_id: UUID | str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            service = build_service(db)
            ticket = service.update_ticket(
                actor,
                _coerce_uuid(ticket_id, "ticket_id"),
                priority=payload.get("priority"),
                category_id=payload.get("category_id"),
            )
            return serialize_ticket_with_metadata(db, ticket)

        return _write(db, action)

    @staticmethod
    def claim_ticket(
        db: Any,
        current_user: User | dict[str, Any],
        ticket_id: UUID | str,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            service = build_service(db)
            ticket = service.claim_ticket(
                actor, _coerce_uuid(ticket_id, "ticket_id")
            )
            return serialize_ticket_with_metadata(db, ticket)

        return _write(db, action)

    @staticmethod
    def assign_ticket(
        db: Any,
        current_user: User | dict[str, Any],
        ticket_id: UUID | str,
        agent_id: UUID | str,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            service = build_service(db)
            ticket = service.assign_ticket(
                actor,
                _coerce_uuid(ticket_id, "ticket_id"),
                _coerce_uuid(agent_id, "agent_id"),
            )
            return serialize_ticket_with_metadata(db, ticket)

        return _write(db, action)

    @staticmethod
    def update_status(
        db: Any,
        current_user: User | dict[str, Any],
        ticket_id: UUID | str,
        new_status: str,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            service = build_service(db)
            ticket = service.update_status(
                actor,
                _coerce_uuid(ticket_id, "ticket_id"),
                new_status,
            )
            return serialize_ticket_with_metadata(db, ticket)

        return _write(db, action)

    @staticmethod
    def resolve_ticket(
        db: Any,
        current_user: User | dict[str, Any],
        ticket_id: UUID | str,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            service = build_service(db)
            ticket = service.resolve_ticket(
                actor, _coerce_uuid(ticket_id, "ticket_id")
            )
            return serialize_ticket_with_metadata(db, ticket)

        return _write(db, action)

    @staticmethod
    def close_ticket(
        db: Any,
        current_user: User | dict[str, Any],
        ticket_id: UUID | str,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            service = build_service(db)
            ticket = service.close_ticket(
                actor, _coerce_uuid(ticket_id, "ticket_id")
            )
            return serialize_ticket_with_metadata(db, ticket)

        return _write(db, action)

    @staticmethod
    def confirm_resolution(
        db: Any,
        current_user: User | dict[str, Any],
        ticket_id: UUID | str,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            service = build_service(db)
            ticket = service.confirm_resolution(
                actor, _coerce_uuid(ticket_id, "ticket_id")
            )
            return serialize_ticket_with_metadata(db, ticket)

        return _write(db, action)

    @staticmethod
    def reopen_ticket(
        db: Any,
        current_user: User | dict[str, Any],
        ticket_id: UUID | str,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            service = build_service(db)
            ticket = service.reopen_ticket(
                actor, _coerce_uuid(ticket_id, "ticket_id")
            )
            return serialize_ticket_with_metadata(db, ticket)

        return _write(db, action)

    @staticmethod
    def rate_ticket(
        db: Any,
        current_user: User | dict[str, Any],
        ticket_id: UUID | str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            service = build_service(db)
            ticket = service.rate_ticket(
                actor,
                _coerce_uuid(ticket_id, "ticket_id"),
                payload.get("rating"),
                feedback=payload.get("feedback"),
            )
            return serialize_ticket_with_metadata(db, ticket)

        return _write(db, action)

    @staticmethod
    def auto_close_tickets(
        db: Any,
        current_user: User | dict[str, Any],
    ) -> dict[str, Any]:
        """Close resolved tickets inactive for 48h (admin-only trigger)."""

        def action():
            actor = actor_from_current_user(current_user)
            require_admin(actor)
            service = build_service(db)
            tickets = service.auto_close_resolved_tickets(actor.id)
            items = serialize_tickets(db, tickets)
            return {"closed_count": len(items), "tickets": items}

        return _write(db, action)
