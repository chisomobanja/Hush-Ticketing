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

# Regular status updates (open -> in_progress additionally requires an assignee,
# and resolved -> open/in_progress must go through the reopen flow).
ALLOWED_TRANSITIONS: dict[str, tuple[str, ...]] = {
    STATUS_OPEN: (STATUS_IN_PROGRESS,),
    STATUS_IN_PROGRESS: (STATUS_PENDING, STATUS_RESOLVED),
    STATUS_PENDING: (STATUS_IN_PROGRESS, STATUS_RESOLVED),
    STATUS_RESOLVED: (STATUS_CLOSED,),
    STATUS_CLOSED: (),
}


def available_transitions(current_status: str) -> tuple[str, ...]:
    """Statuses reachable from ``current_status`` via a regular update."""
    return ALLOWED_TRANSITIONS.get(current_status, ())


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
