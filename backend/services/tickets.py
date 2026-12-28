"""Ticket creation, querying, assignment and lifecycle transitions."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Sequence
from uuid import UUID

from .attachments import (
    AttachmentInput,
    AttachmentService,
    validate_attachment_input,
)
from .constants import (
    DEFAULT_PRIORITY,
    OPEN_STATUSES,
    PRIORITIES,
    ROLE_ADMIN,
    ROLE_AGENT,
    ROLE_END_USER,
    STATUSES,
    STATUS_CLOSED,
    STATUS_IN_PROGRESS,
    STATUS_OPEN,
    STATUS_PENDING,
    STATUS_RESOLVED,
    SUPPORT_ROLES,
    MAX_TICKET_TITLE_LENGTH,
)
from .contracts import Page, RepositorySet, TicketFilters
from .entities import Ticket
from .errors import (
    ConflictError,
    InvalidTransition,
    NotFoundError,
    PermissionDenied,
    ValidationError,
)
from .history import HistoryService
from .lifecycle import (
    ACTION_CONFIRM_RESOLUTION,
    ACTION_REOPEN,
    available_status_actions,
    available_transitions,
    next_status_after_reopen,
    validate_transition,
)
from .notifications import NotificationService
from .permissions import (
    ensure_active,
    is_agent,
    is_support,
    require_known_role,
    require_support,
    require_view_ticket,
)
from .sla import (
    SlaService,
    auto_close_cutoff,
    compute_due_at,
    is_within_reopen_window,
)
from .utils import (
    normalize_choice,
    require_text,
    resolve_now,
    resolve_optional_datetime,
    validate_pagination,
)


class TicketService:
    def __init__(self, repos: RepositorySet) -> None:
        self.repos = repos
        self.history = HistoryService(repos)
        self.notifications = NotificationService(repos)
        self.sla = SlaService(repos)
        self.attachments = AttachmentService(repos)

    # ------------------------------------------------------------------ helpers
    def _get_ticket(self, ticket_id: UUID) -> Ticket:
        ticket = self.repos.tickets.get_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError(f"Ticket {ticket_id} was not found")
        return ticket

    # ------------------------------------------------------------------ create
    def create_ticket(
        self,
        actor,
        title: str,
        description: str,
        category_id: int | None,
        *,
        priority: str | None = None,
        attachments: Sequence[AttachmentInput] | None = None,
        now: datetime | None = None,
    ) -> Ticket:
        actor = require_known_role(actor)

        clean_title = require_text(
            title, "Title", max_length=MAX_TICKET_TITLE_LENGTH
        )
        clean_description = require_text(description, "Description")

        if category_id is None:
            raise ValidationError("Category is required")
        if isinstance(category_id, bool) or not isinstance(category_id, int):
            raise ValidationError("Category is required")
        category = self.repos.categories.get_by_id(category_id)
        if category is None or not category.is_active:
            raise ValidationError("Category was not found or is inactive")

        chosen_priority = (
            DEFAULT_PRIORITY
            if priority is None
            else normalize_choice(priority, PRIORITIES, "priority")
        )

        validated_attachments = [
            validate_attachment_input(item) for item in (attachments or [])
        ]

        at = resolve_now(now)
        policy = self.sla.get_policy(chosen_priority)

        ticket = Ticket(
            title=clean_title,
            description=clean_description,
            requester_id=actor.id,
            status=STATUS_OPEN,
            priority=chosen_priority,
            category_id=category_id,
            due_at=compute_due_at(at, policy),
            created_at=at,
            updated_at=at,
        )
        ticket = self.repos.tickets.create(ticket)

        self.history.log(
            ticket.id, actor.id, "status", None, STATUS_OPEN, now=at
        )
        for item in validated_attachments:
            self.attachments.add_attachment(actor, ticket.id, item, now=at)
        self._notify_created(actor, ticket, at)
        return ticket

    def _notify_created(self, actor, ticket: Ticket, at: datetime) -> None:
        self.notifications.create(
            ticket.requester_id,
            f"Ticket {ticket.ticket_code} created",
            (
                f'Your ticket "{ticket.title}" has been received and is '
                "awaiting support."
            ),
            ticket_id=ticket.id,
            now=at,
        )
        staff_ids = [
            user.id
            for user in self.repos.users.list_support_staff()
            if user.id != actor.id
        ]
        if staff_ids:
            self.notifications.create_many(
                staff_ids,
                f"New ticket {ticket.ticket_code}",
                (
                    f"{actor.full_name} submitted ticket {ticket.ticket_code} "
                    f"({ticket.priority}): {ticket.title}"
                ),
                ticket_id=ticket.id,
                now=at,
            )

    # ------------------------------------------------------------------ queries
    def get_ticket(self, actor, ticket_id: UUID) -> Ticket:
        actor = ensure_active(actor)
        ticket = self._get_ticket(ticket_id)
        require_view_ticket(actor, ticket)
        return ticket

    def list_tickets(
        self,
        actor,
        *,
        search: str | None = None,
        status: str | None = None,
        priority: str | None = None,
        category_id: int | None = None,
        assigned_agent_id: UUID | None = None,
        unassigned_only: bool = False,
        overdue_only: bool = False,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[Ticket]:
        actor = require_known_role(actor)
        page, page_size = validate_pagination(page, page_size)

        statuses = None
        if status is not None:
            statuses = (normalize_choice(status, STATUSES, "status"),)
        if overdue_only:
            statuses = (
                OPEN_STATUSES
                if statuses is None
                else tuple(item for item in statuses if item in OPEN_STATUSES)
            )
        priorities = None
        if priority is not None:
            priorities = (normalize_choice(priority, PRIORITIES, "priority"),)

        from_dt = resolve_optional_datetime(date_from)
        to_dt = resolve_optional_datetime(date_to)
        if from_dt is not None and to_dt is not None and from_dt > to_dt:
            raise ValidationError("date_from must not be after date_to")

        clean_search = None
        if isinstance(search, str) and search.strip():
            clean_search = search.strip()

        filters = TicketFilters(
            search=clean_search,
            statuses=statuses,
            priorities=priorities,
            category_id=category_id,
            assigned_agent_id=assigned_agent_id,
            unassigned=True if unassigned_only else None,
            due_before=resolve_now() if overdue_only else None,
            date_from=from_dt,
            date_to=to_dt,
        )
        if actor.role == ROLE_END_USER:
            filters = replace(filters, requester_id=actor.id)
        elif actor.role == ROLE_AGENT:
            filters = replace(filters, unassigned_or_agent_id=actor.id)
        elif actor.role != ROLE_ADMIN:
            raise PermissionDenied("Unknown user role")

        return self.repos.tickets.list(
            filters, page=page, page_size=page_size
        )

    # ------------------------------------------------------------------ updates
    def update_ticket(
        self,
        actor,
        ticket_id: UUID,
        *,
        priority: str | None = None,
        category_id: int | None = None,
        now: datetime | None = None,
    ) -> Ticket:
        actor = require_support(actor)
        ticket = self._get_ticket(ticket_id)
        require_view_ticket(actor, ticket)

        if priority is None and category_id is None:
            raise ValidationError("No fields to update were provided")
        if ticket.status in (STATUS_RESOLVED, STATUS_CLOSED):
            raise ConflictError(
                "Resolved or closed tickets cannot be modified"
            )

        # Validate everything before mutating the ticket so a failed validation
        # cannot leave a dirty entity in the session.
        new_priority = ticket.priority
        new_due_at = ticket.due_at
        new_category_id = ticket.category_id
        changes: list[tuple[str, object, object]] = []

        if priority is not None:
            normalized = normalize_choice(priority, PRIORITIES, "priority")
            if normalized != ticket.priority:
                new_due_at = self.sla.due_at_for(ticket.created_at, normalized)
                new_priority = normalized
                changes.append(("priority", ticket.priority, normalized))

        if category_id is not None:
            if isinstance(category_id, bool) or not isinstance(category_id, int):
                raise ValidationError("category_id must be an integer")
            if category_id != ticket.category_id:
                category = self.repos.categories.get_by_id(category_id)
                if category is None or not category.is_active:
                    raise ValidationError("Category was not found or is inactive")
                new_category_id = category_id
                changes.append(("category_id", ticket.category_id, category_id))

        if not changes:
            return ticket

        at = resolve_now(now)
        ticket.priority = new_priority
        ticket.due_at = new_due_at
        ticket.category_id = new_category_id
        ticket.updated_at = at
        ticket = self.repos.tickets.save(ticket)
        for field_name, old, new in changes:
            self.history.log(
                ticket.id, actor.id, field_name, old, new, now=at
            )
        return ticket

    # --------------------------------------------------------------- assignment
    def assign_ticket(
        self,
        actor,
        ticket_id: UUID,
        agent_id: UUID,
        *,
        now: datetime | None = None,
    ) -> Ticket:
        actor = require_support(actor)
        ticket = self._get_ticket(ticket_id)
        require_view_ticket(actor, ticket)

        if ticket.status in (STATUS_RESOLVED, STATUS_CLOSED):
            raise ConflictError("Resolved or closed tickets cannot be assigned")

        assignee = self.repos.users.get_by_id(agent_id)
        if assignee is None:
            raise ValidationError("Assignee was not found")
        if assignee.role not in SUPPORT_ROLES or not assignee.is_active:
            raise ValidationError(
                "Assignee must be an active agent or administrator"
            )
        if (
            is_agent(actor)
            and ticket.assigned_agent_id is None
            and agent_id != actor.id
        ):
            raise PermissionDenied(
                "Agents can only claim unassigned tickets for themselves"
            )

        at = resolve_now(now)
        old_status = ticket.status
        old_assignee = ticket.assigned_agent_id
        assignee_changed = old_assignee != agent_id
        status_changed = old_status == STATUS_OPEN

        if not assignee_changed and not status_changed:
            return ticket

        if assignee_changed:
            ticket.assigned_agent_id = agent_id
        if status_changed:
            ticket.status = STATUS_IN_PROGRESS
        ticket.updated_at = at
        ticket = self.repos.tickets.save(ticket)

        if assignee_changed:
            self.history.log(
                ticket.id,
                actor.id,
                "assigned_agent_id",
                old_assignee,
                agent_id,
                now=at,
            )
            if agent_id != actor.id:
                self.notifications.create(
                    agent_id,
                    f"Ticket {ticket.ticket_code} assigned to you",
                    (
                        f"You have been assigned ticket {ticket.ticket_code}: "
                        f"{ticket.title}"
                    ),
                    ticket_id=ticket.id,
                    now=at,
                )
        if status_changed:
            self.history.log(
                ticket.id,
                actor.id,
                "status",
                old_status,
                STATUS_IN_PROGRESS,
                now=at,
            )
            self._notify_status_changed(
                actor, ticket, old_status, STATUS_IN_PROGRESS, at
            )
        return ticket

    def claim_ticket(
        self, actor, ticket_id: UUID, *, now: datetime | None = None
    ) -> Ticket:
        actor = require_support(actor)
        return self.assign_ticket(actor, ticket_id, actor.id, now=now)

    # --------------------------------------------------------------- lifecycle
    def update_status(
        self,
        actor,
        ticket_id: UUID,
        new_status: str,
        *,
        now: datetime | None = None,
    ) -> Ticket:
        actor = require_support(actor)
        ticket = self._get_ticket(ticket_id)
        require_view_ticket(actor, ticket)

        target = normalize_choice(new_status, STATUSES, "status")
        if target == ticket.status:
            return ticket

        old = ticket.status
        if (
            old == STATUS_OPEN
            and target == STATUS_IN_PROGRESS
            and ticket.assigned_agent_id is None
        ):
            raise InvalidTransition(
                "Assign the ticket to an agent before starting work"
            )
        if old == STATUS_RESOLVED and target in (
            STATUS_OPEN,
            STATUS_IN_PROGRESS,
        ):
            raise InvalidTransition(
                "Use reopen_ticket() to reopen a resolved ticket"
            )
        validate_transition(old, target)

        at = resolve_now(now)
        ticket.status = target
        ticket.updated_at = at
        if target == STATUS_RESOLVED:
            ticket.resolved_at = at
            ticket.closed_at = None
        elif target == STATUS_CLOSED:
            ticket.closed_at = at

        ticket = self.repos.tickets.save(ticket)
        self.history.log(
            ticket.id, actor.id, "status", old, target, now=at
        )
        self._notify_status_changed(actor, ticket, old, target, at)
        return ticket

    def get_available_transitions(
        self,
        actor,
        ticket_id: UUID,
        *,
        now: datetime | None = None,
    ) -> list[str]:
        """Statuses the actor can set via update_status() right now.

        Reopening a resolved ticket is a separate action; use
        can_reopen_ticket() for that.
        """
        actor = require_known_role(actor)
        ticket = self._get_ticket(ticket_id)
        require_view_ticket(actor, ticket)
        if not is_support(actor):
            return []
        if ticket.status == STATUS_OPEN:
            return (
                [STATUS_IN_PROGRESS]
                if ticket.assigned_agent_id is not None
                else []
            )
        return list(available_transitions(ticket.status))

    def can_reopen_ticket(
        self,
        actor,
        ticket_id: UUID,
        *,
        now: datetime | None = None,
    ) -> bool:
        actor = require_known_role(actor)
        ticket = self._get_ticket(ticket_id)
        require_view_ticket(actor, ticket)
        if ticket.status != STATUS_RESOLVED:
            return False
        return is_within_reopen_window(ticket, resolve_now(now))

    def can_confirm_resolution(self, actor, ticket_id: UUID) -> bool:
        """Whether ``actor`` can close this ticket by confirming the fix."""
        actor = require_known_role(actor)
        ticket = self._get_ticket(ticket_id)
        require_view_ticket(actor, ticket)
        return (
            actor.id == ticket.requester_id
            and ticket.status == STATUS_RESOLVED
        )

    def get_available_actions(
        self,
        actor,
        ticket_id: UUID,
        *,
        now: datetime | None = None,
    ) -> list[str]:
        """Action identifiers the actor may perform on this ticket right now.

        Covers lifecycle actions only (status transitions, reopen, requester
        resolution confirmation). Assignment/claim and comments are separate
        features.
        """
        actor = require_known_role(actor)
        ticket = self._get_ticket(ticket_id)
        require_view_ticket(actor, ticket)

        if is_support(actor):
            actions = list(
                available_status_actions(
                    ticket.status,
                    has_assignee=ticket.assigned_agent_id is not None,
                )
            )
            if ticket.status == STATUS_RESOLVED and is_within_reopen_window(
                ticket, resolve_now(now)
            ):
                actions.append(ACTION_REOPEN)
            return actions

        if actor.id != ticket.requester_id or ticket.status != STATUS_RESOLVED:
            return []
        actions = [ACTION_CONFIRM_RESOLUTION]
        if is_within_reopen_window(ticket, resolve_now(now)):
            actions.append(ACTION_REOPEN)
        return actions

    def confirm_resolution(
        self,
        actor,
        ticket_id: UUID,
        *,
        now: datetime | None = None,
    ) -> Ticket:
        """Requester confirms a resolved ticket is fixed and closes it."""
        actor = require_known_role(actor)
        ticket = self._get_ticket(ticket_id)
        require_view_ticket(actor, ticket)
        if actor.id != ticket.requester_id:
            raise PermissionDenied(
                "Only the requester can confirm resolution"
            )
        if ticket.status != STATUS_RESOLVED:
            raise InvalidTransition(
                "Only resolved tickets can be confirmed as resolved"
            )

        at = resolve_now(now)
        ticket.status = STATUS_CLOSED
        ticket.closed_at = at
        ticket.updated_at = at
        ticket = self.repos.tickets.save(ticket)

        self.history.log(
            ticket.id,
            actor.id,
            "status",
            STATUS_RESOLVED,
            STATUS_CLOSED,
            now=at,
        )
        self._notify_confirmed_closed(actor, ticket, at)
        return ticket

    def _notify_confirmed_closed(
        self, actor, ticket: Ticket, at: datetime
    ) -> None:
        if (
            ticket.assigned_agent_id is not None
            and ticket.assigned_agent_id != actor.id
        ):
            recipients = [ticket.assigned_agent_id]
        else:
            recipients = [
                staff.id
                for staff in self.repos.users.list_support_staff()
                if staff.id != actor.id
            ]
        if not recipients:
            return
        self.notifications.create_many(
            recipients,
            f"Ticket {ticket.ticket_code} confirmed resolved",
            (
                f"{actor.full_name} confirmed the issue on ticket "
                f"{ticket.ticket_code} is resolved; the ticket is now closed."
            ),
            ticket_id=ticket.id,
            now=at,
        )

    def resolve_ticket(
        self, actor, ticket_id: UUID, *, now: datetime | None = None
    ) -> Ticket:
        return self.update_status(actor, ticket_id, STATUS_RESOLVED, now=now)

    def close_ticket(
        self, actor, ticket_id: UUID, *, now: datetime | None = None
    ) -> Ticket:
        return self.update_status(actor, ticket_id, STATUS_CLOSED, now=now)

    def reopen_ticket(
        self, actor, ticket_id: UUID, *, now: datetime | None = None
    ) -> Ticket:
        actor = ensure_active(actor)
        ticket = self._get_ticket(ticket_id)
        require_view_ticket(actor, ticket)

        if ticket.status != STATUS_RESOLVED:
            raise InvalidTransition("Only resolved tickets can be reopened")

        at = resolve_now(now)
        if not is_within_reopen_window(ticket, at):
            raise ConflictError("The reopen window has expired")

        old = ticket.status
        new_status = next_status_after_reopen(
            ticket.assigned_agent_id is not None
        )
        ticket.status = new_status
        ticket.resolved_at = None
        ticket.closed_at = None
        ticket.updated_at = at
        ticket = self.repos.tickets.save(ticket)

        self.history.log(
            ticket.id, actor.id, "status", old, new_status, now=at
        )
        self._notify_reopened(actor, ticket, at)
        return ticket

    def _notify_reopened(self, actor, ticket: Ticket, at: datetime) -> None:
        if actor.id == ticket.requester_id:
            if ticket.assigned_agent_id is not None:
                recipients = [
                    ticket.assigned_agent_id
                    if ticket.assigned_agent_id != actor.id
                    else None
                ]
            else:
                recipients = [
                    staff.id
                    for staff in self.repos.users.list_support_staff()
                    if staff.id != actor.id
                ]
            recipients = [r for r in recipients if r is not None]
        else:
            recipients = [ticket.requester_id]
            if (
                ticket.assigned_agent_id is not None
                and ticket.assigned_agent_id != actor.id
                and ticket.assigned_agent_id != ticket.requester_id
            ):
                recipients.append(ticket.assigned_agent_id)
        if recipients:
            self.notifications.create_many(
                recipients,
                f"Ticket {ticket.ticket_code} reopened",
                f"Ticket {ticket.ticket_code} has been reopened.",
                ticket_id=ticket.id,
                now=at,
            )

    def rate_ticket(
        self,
        actor,
        ticket_id: UUID,
        rating: int,
        feedback: str | None = None,
        *,
        now: datetime | None = None,
    ) -> Ticket:
        actor = ensure_active(actor)
        ticket = self._get_ticket(ticket_id)
        if actor.id != ticket.requester_id:
            raise PermissionDenied("Only the requester can rate this ticket")
        if ticket.status != STATUS_CLOSED:
            raise ConflictError("Only closed tickets can be rated")
        if (
            isinstance(rating, bool)
            or not isinstance(rating, int)
            or rating < 1
            or rating > 5
        ):
            raise ValidationError("Rating must be an integer between 1 and 5")
        if ticket.satisfaction_rating is not None:
            raise ConflictError("This ticket has already been rated")

        if feedback is not None and not isinstance(feedback, str):
            raise ValidationError("Feedback must be a string")
        clean_feedback = feedback.strip() if isinstance(feedback, str) else None
        if not clean_feedback:
            clean_feedback = None

        at = resolve_now(now)
        ticket.satisfaction_rating = rating
        ticket.satisfaction_feedback = clean_feedback
        ticket.updated_at = at
        return self.repos.tickets.save(ticket)

    # ------------------------------------------------------------- auto-close
    def auto_close_resolved_tickets(
        self,
        system_actor_id: UUID,
        *,
        now: datetime | None = None,
    ) -> list[Ticket]:
        """Close resolved tickets inactive for 48h. Call from a scheduled job."""
        if system_actor_id is None:
            raise ValidationError("system_actor_id is required")
        if self.repos.users.get_by_id(system_actor_id) is None:
            raise ValidationError(
                "system_actor_id must reference an existing user"
            )
        at = resolve_now(now)
        cutoff = auto_close_cutoff(at)
        due = self.repos.tickets.list_resolved_before(cutoff)
        closed: list[Ticket] = []
        for ticket in due:
            if ticket.status != STATUS_RESOLVED:
                continue
            ticket.status = STATUS_CLOSED
            ticket.closed_at = at
            ticket.updated_at = at
            saved = self.repos.tickets.save(ticket)
            self.history.log(
                saved.id,
                system_actor_id,
                "status",
                STATUS_RESOLVED,
                STATUS_CLOSED,
                now=at,
            )
            self.notifications.create(
                saved.requester_id,
                f"Ticket {saved.ticket_code} closed automatically",
                (
                    f"Ticket {saved.ticket_code} was automatically closed after "
                    "48 hours in resolved status."
                ),
                ticket_id=saved.id,
                now=at,
            )
            closed.append(saved)
        return closed

    # ------------------------------------------------------------ notifications
    def _notify_status_changed(
        self,
        actor,
        ticket: Ticket,
        old_status: str,
        new_status: str,
        at: datetime,
    ) -> None:
        recipients: list[UUID] = []
        if ticket.requester_id != actor.id:
            recipients.append(ticket.requester_id)
        if (
            ticket.assigned_agent_id is not None
            and ticket.assigned_agent_id != actor.id
            and ticket.assigned_agent_id != ticket.requester_id
        ):
            recipients.append(ticket.assigned_agent_id)
        if not recipients:
            return

        code = ticket.ticket_code
        if new_status == STATUS_RESOLVED:
            title = f"Ticket {code} resolved"
            message = (
                f"Ticket {code} has been marked resolved. Please confirm or "
                "reopen it if the issue persists."
            )
        elif new_status == STATUS_CLOSED:
            title = f"Ticket {code} closed"
            message = f"Ticket {code} has been closed."
        elif new_status == STATUS_PENDING:
            title = f"Ticket {code} is awaiting your response"
            message = f"Ticket {code} is pending and awaiting your response."
        else:
            title = f"Ticket {code} status updated"
            message = (
                f"Ticket {code} status changed from {old_status} to {new_status}."
            )
        self.notifications.create_many(
            recipients, title, message, ticket_id=ticket.id, now=at
        )
