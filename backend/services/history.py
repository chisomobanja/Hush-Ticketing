"""Append-only ticket history / audit log."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from .contracts import Page, RepositorySet
from .entities import TicketHistory
from .errors import NotFoundError
from .permissions import ensure_active, require_view_ticket
from .utils import resolve_now, stringify_history_value, validate_pagination


class HistoryService:
    def __init__(self, repos: RepositorySet) -> None:
        self.repos = repos

    def log(
        self,
        ticket_id: UUID,
        changed_by: UUID,
        field_changed: str,
        old_value: Any,
        new_value: Any,
        *,
        now: datetime | None = None,
    ) -> TicketHistory:
        """Append one audit entry. There is intentionally no update/delete API."""
        entry = TicketHistory(
            ticket_id=ticket_id,
            changed_by=changed_by,
            field_changed=field_changed,
            old_value=stringify_history_value(old_value),
            new_value=stringify_history_value(new_value),
            created_at=resolve_now(now),
        )
        return self.repos.history.add(entry)

    def list_for_ticket(
        self,
        actor,
        ticket_id: UUID,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[TicketHistory]:
        ensure_active(actor)
        page, page_size = validate_pagination(page, page_size)
        ticket = self.repos.tickets.get_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError(f"Ticket {ticket_id} was not found")
        require_view_ticket(actor, ticket)
        return self.repos.history.list_by_ticket(
            ticket_id, page=page, page_size=page_size
        )
