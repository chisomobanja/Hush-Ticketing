"""Canonical ticket status workflow (SRS FR-3.1 / FR-3.2).

Kept as pure functions so controllers, services and tests share one source of
truth for allowed transitions.
"""

from __future__ import annotations

from .constants import (
    STATUS_CLOSED,
    STATUS_IN_PROGRESS,
    STATUS_OPEN,
    STATUS_PENDING,
    STATUS_RESOLVED,
    STATUSES,
)
from .errors import InvalidTransition

# Action identifiers returned by TicketService.get_available_actions() so
# controllers can render/guard UI buttons without duplicating workflow rules.
ACTION_START = "start"
ACTION_MARK_PENDING = "mark_pending"
ACTION_RESUME = "resume"
ACTION_RESOLVE = "resolve"
ACTION_CLOSE = "close"
ACTION_REOPEN = "reopen"
ACTION_CONFIRM_RESOLUTION = "confirm_resolution"

# Regular status updates (open -> in_progress additionally requires an assignee,
# and resolved -> open/in_progress must go through the reopen flow).
ALLOWED_TRANSITIONS: dict[str, tuple[str, ...]] = {
    STATUS_OPEN: (STATUS_IN_PROGRESS,),
    STATUS_IN_PROGRESS: (STATUS_PENDING, STATUS_RESOLVED),
    STATUS_PENDING: (STATUS_IN_PROGRESS, STATUS_RESOLVED),
    STATUS_RESOLVED: (STATUS_CLOSED,),
    STATUS_CLOSED: (),
}

TRANSITION_ACTIONS: dict[tuple[str, str], str] = {
    (STATUS_OPEN, STATUS_IN_PROGRESS): ACTION_START,
    (STATUS_IN_PROGRESS, STATUS_PENDING): ACTION_MARK_PENDING,
    (STATUS_IN_PROGRESS, STATUS_RESOLVED): ACTION_RESOLVE,
    (STATUS_PENDING, STATUS_IN_PROGRESS): ACTION_RESUME,
    (STATUS_PENDING, STATUS_RESOLVED): ACTION_RESOLVE,
    (STATUS_RESOLVED, STATUS_CLOSED): ACTION_CLOSE,
}


def available_transitions(current_status: str) -> tuple[str, ...]:
    """Statuses reachable from ``current_status`` via a regular update."""
    return ALLOWED_TRANSITIONS.get(current_status, ())


def available_status_actions(
    current_status: str, *, has_assignee: bool = True
) -> tuple[str, ...]:
    """Regular status-change actions available from ``current_status``.

    ``open -> in_progress`` requires an assignee (assign/claim first). Reopen
    and requester confirmation are separate actions handled by TicketService.
    """
    if current_status == STATUS_OPEN and not has_assignee:
        return ()
    return tuple(
        TRANSITION_ACTIONS[(current_status, target)]
        for target in available_transitions(current_status)
        if (current_status, target) in TRANSITION_ACTIONS
    )


def action_for_transition(
    current_status: str, new_status: str
) -> str | None:
    """Action identifier for a regular status transition, if defined."""
    return TRANSITION_ACTIONS.get((current_status, new_status))


def can_transition(current_status: str, new_status: str) -> bool:
    return new_status in available_transitions(current_status)


def validate_transition(current_status: str, new_status: str) -> None:
    """Raise InvalidTransition unless the transition is allowed."""
    if current_status not in STATUSES:
        raise InvalidTransition(f"Unknown current ticket status '{current_status}'")
    if new_status not in STATUSES:
        raise InvalidTransition(f"Unknown target ticket status '{new_status}'")
    if current_status == new_status:
        raise InvalidTransition(f"Ticket is already in status '{current_status}'")
    if not can_transition(current_status, new_status):
        if current_status == STATUS_CLOSED:
            raise InvalidTransition("Closed tickets cannot change status")
        raise InvalidTransition(
            f"Cannot change ticket status from '{current_status}' to '{new_status}'"
        )


def is_terminal(status: str) -> bool:
    return status == STATUS_CLOSED


def next_status_after_reopen(has_assignee: bool) -> str:
    return STATUS_IN_PROGRESS if has_assignee else STATUS_OPEN
