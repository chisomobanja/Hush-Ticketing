"""SLA calculations, breach checks and lifecycle-window helpers."""

from __future__ import annotations

from datetime import datetime, timedelta

from .constants import (
    AUTO_CLOSE_AFTER_HOURS,
    REOPEN_WINDOW_HOURS,
    STATUS_CLOSED,
    STATUS_RESOLVED,
)
from .contracts import RepositorySet
from .entities import SlaPolicy, Ticket
from .errors import ConfigurationError
from .utils import resolve_now


def compute_due_at(created_at: datetime, policy: SlaPolicy) -> datetime:
    return created_at + timedelta(minutes=policy.resolution_minutes)


def compute_first_response_deadline(
    created_at: datetime, policy: SlaPolicy
) -> datetime:
    return created_at + timedelta(minutes=policy.first_response_minutes)


def is_first_response_breached(
    ticket: Ticket, policy: SlaPolicy, now: datetime | None = None
) -> bool:
    if ticket.first_responded_at is not None:
        return False
    at = resolve_now(now)
    deadline = compute_first_response_deadline(ticket.created_at, policy)
    return at > deadline


def is_resolution_breached(
    ticket: Ticket, now: datetime | None = None
) -> bool:
    if ticket.status in (STATUS_RESOLVED, STATUS_CLOSED):
        return False
    if ticket.due_at is None:
        return False
    return resolve_now(now) > ticket.due_at


def reopen_deadline(ticket: Ticket) -> datetime | None:
    if ticket.resolved_at is None:
        return None
    return ticket.resolved_at + timedelta(hours=REOPEN_WINDOW_HOURS)


def is_within_reopen_window(
    ticket: Ticket, now: datetime | None = None
) -> bool:
    deadline = reopen_deadline(ticket)
    if deadline is None:
        return False
    return resolve_now(now) <= deadline


def auto_close_cutoff(now: datetime | None = None) -> datetime:
    return resolve_now(now) - timedelta(hours=AUTO_CLOSE_AFTER_HOURS)


class SlaService:
    def __init__(self, repos: RepositorySet) -> None:
        self.repos = repos

    def get_policy(self, priority: str) -> SlaPolicy:
        policy = self.repos.sla_policies.get_by_priority(priority)
        if policy is None:
            raise ConfigurationError(
                f"No SLA policy is configured for priority '{priority}'"
            )
        return policy

    def due_at_for(self, created_at: datetime, priority: str) -> datetime:
        policy = self.get_policy(priority)
        return compute_due_at(created_at, policy)

    def first_response_deadline_for(self, ticket: Ticket) -> datetime:
        policy = self.get_policy(ticket.priority)
        return compute_first_response_deadline(ticket.created_at, policy)

    def is_first_response_breached(
        self, ticket: Ticket, now: datetime | None = None
    ) -> bool:
        policy = self.repos.sla_policies.get_by_priority(ticket.priority)
        if policy is None:
            raise ConfigurationError(
                f"No SLA policy is configured for priority '{ticket.priority}'"
            )
        return is_first_response_breached(ticket, policy, now)

    def is_resolution_breached(
        self, ticket: Ticket, now: datetime | None = None
    ) -> bool:
        return is_resolution_breached(ticket, now)
