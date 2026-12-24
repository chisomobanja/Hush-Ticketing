"""Ticket comment threads: public replies and internal agent notes."""

from __future__ import annotations

from datetime import datetime
from typing import Sequence
from uuid import UUID

from .attachments import (
    AttachmentInput,
    AttachmentService,
    validate_attachment_input,
)
from .constants import STATUS_CLOSED
from .contracts import Page, RepositorySet
from .entities import Ticket, TicketComment
from .errors import ConflictError, NotFoundError, ValidationError
from .notifications import NotificationService
from .permissions import (
    ensure_active,
    is_support,
    require_support,
    require_view_ticket,
)
from .utils import resolve_now, validate_pagination


class CommentService:
    def __init__(self, repos: RepositorySet) -> None:
        self.repos = repos
        self.notifications = NotificationService(repos)
        self.attachments = AttachmentService(repos)

    def _get_ticket(self, ticket_id: UUID) -> Ticket:
        ticket = self.repos.tickets.get_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError(f"Ticket {ticket_id} was not found")
        return ticket

    def add_comment(
        self,
        actor,
        ticket_id: UUID,
        body: str,
        *,
        is_internal: bool = False,
        attachments: Sequence[AttachmentInput] | None = None,
        now: datetime | None = None,
    ) -> TicketComment:
        ensure_active(actor)
        ticket = self._get_ticket(ticket_id)
        require_view_ticket(actor, ticket)

        is_internal = bool(is_internal)
        if is_internal:
            require_support(actor)

        if ticket.status == STATUS_CLOSED:
            raise ConflictError("Comments cannot be added to a closed ticket")

        if not isinstance(body, str) or not body.strip():
            raise ValidationError("Comment body is required")
        cleaned_body = body.strip()

        validated_attachments = [
            validate_attachment_input(item) for item in (attachments or [])
        ]
        at = resolve_now(now)

        comment = TicketComment(
            ticket_id=ticket_id,
            author_id=actor.id,
            body=cleaned_body,
            is_internal=is_internal,
            created_at=at,
            updated_at=at,
        )
        comment = self.repos.comments.create(comment)

        # First public reply from support counts as the first response.
        if (
            not is_internal
            and is_support(actor)
            and ticket.first_responded_at is None
        ):
            ticket.first_responded_at = at
            ticket.updated_at = at
            self.repos.tickets.save(ticket)

        for item in validated_attachments:
            self.attachments.add_attachment(
                actor, ticket_id, item, comment_id=comment.id, now=at
            )

        if not is_internal:
            self._notify_new_comment(actor, ticket, at)
        return comment

    def list_comments(
        self,
        actor,
        ticket_id: UUID,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[TicketComment]:
        ensure_active(actor)
        page, page_size = validate_pagination(page, page_size)
        ticket = self._get_ticket(ticket_id)
        require_view_ticket(actor, ticket)
        return self.repos.comments.list_by_ticket(
            ticket_id,
            include_internal=is_support(actor),
            page=page,
            page_size=page_size,
        )

    def _notify_new_comment(
        self, actor, ticket: Ticket, at: datetime
    ) -> None:
        if is_support(actor):
            if ticket.requester_id != actor.id:
                self.notifications.create(
                    ticket.requester_id,
                    f"New reply on {ticket.ticket_code}",
                    (
                        f"{actor.full_name} replied to your ticket "
                        f"{ticket.ticket_code}."
                    ),
                    ticket_id=ticket.id,
                    now=at,
                )
            return

        if ticket.assigned_agent_id is not None:
            recipients = (
                [ticket.assigned_agent_id]
                if ticket.assigned_agent_id != actor.id
                else []
            )
        else:
            recipients = [
                staff.id
                for staff in self.repos.users.list_support_staff()
                if staff.id != actor.id
            ]
        if recipients:
            self.notifications.create_many(
                recipients,
                f"New comment on {ticket.ticket_code}",
                f"{actor.full_name} commented on ticket {ticket.ticket_code}.",
                ticket_id=ticket.id,
                now=at,
            )
