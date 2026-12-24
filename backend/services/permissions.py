"""Role-based access rules shared by all services."""

from __future__ import annotations

from .constants import ROLE_ADMIN, ROLE_AGENT, ROLE_END_USER
from .entities import Ticket, User
from .errors import PermissionDenied


def ensure_active(actor: User | None) -> User:
    if actor is None:
        raise PermissionDenied("Authentication is required")
    if not actor.is_active:
        raise PermissionDenied("Your account is inactive")
    return actor


def is_admin(actor: User) -> bool:
    return actor.role == ROLE_ADMIN


def is_agent(actor: User) -> bool:
    return actor.role == ROLE_AGENT


def is_support(actor: User) -> bool:
    """Agents and admins (admins inherit all agent permissions)."""
    return actor.role in (ROLE_AGENT, ROLE_ADMIN)


def require_admin(actor: User | None) -> User:
    actor = ensure_active(actor)
    if not is_admin(actor):
        raise PermissionDenied("Administrator access is required")
    return actor


def require_support(actor: User | None) -> User:
    actor = ensure_active(actor)
    if not is_support(actor):
        raise PermissionDenied("Agent or administrator access is required")
    return actor


def can_view_ticket(actor: User, ticket: Ticket) -> bool:
    if actor.id == ticket.requester_id:
        return True
    if is_admin(actor):
        return True
    if is_agent(actor):
        # SRS 2.2: agents see all unassigned tickets and their own tickets.
        return (
            ticket.assigned_agent_id is None
            or ticket.assigned_agent_id == actor.id
        )
    return False


def require_view_ticket(actor: User | None, ticket: Ticket) -> User:
    actor = ensure_active(actor)
    if not can_view_ticket(actor, ticket):
        raise PermissionDenied("You do not have access to this ticket")
    return actor


def require_known_role(actor: User | None) -> User:
    actor = ensure_active(actor)
    if actor.role not in (ROLE_END_USER, ROLE_AGENT, ROLE_ADMIN):
        raise PermissionDenied("Unknown user role")
    return actor
