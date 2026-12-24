"""Dashboard summaries and admin reporting."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import datetime

from .constants import (
    HIGH_PRIORITIES,
    OPEN_STATUSES,
    STATUS_CLOSED,
    STATUS_IN_PROGRESS,
    STATUS_OPEN,
    STATUS_PENDING,
    STATUS_RESOLVED,
)
from .contracts import (
    AgentResolutionRow,
    CategoryVolumeRow,
    PriorityVolumeRow,
    RepositorySet,
    TicketFilters,
)
from .errors import ValidationError
from .permissions import ensure_active, require_admin, require_support
from .utils import resolve_now, resolve_optional_datetime


@dataclass(frozen=True)
class EndUserDashboard:
    open: int
    in_progress: int
    pending: int
    resolved: int
    closed: int

    @property
    def total(self) -> int:
        return (
            self.open
            + self.in_progress
            + self.pending
            + self.resolved
            + self.closed
        )


@dataclass(frozen=True)
class AgentDashboard:
    total_open: int
    unassigned: int
    high_priority: int
    overdue: int
    first_response_breached: int


@dataclass(frozen=True)
class AdminReport:
    date_from: datetime | None
    date_to: datetime | None
    generated_at: datetime
    volume_by_category: list[CategoryVolumeRow]
    volume_by_priority: list[PriorityVolumeRow]
    average_first_response_minutes: float | None
    average_resolution_minutes: float | None
    resolved_per_agent: list[AgentResolutionRow]


class ReportService:
    def __init__(self, repos: RepositorySet) -> None:
        self.repos = repos

    def end_user_dashboard(self, actor) -> EndUserDashboard:
        actor = ensure_active(actor)
        counts = self.repos.reports.status_counts_for_requester(actor.id)
        return EndUserDashboard(
            open=counts.get(STATUS_OPEN, 0),
            in_progress=counts.get(STATUS_IN_PROGRESS, 0),
            pending=counts.get(STATUS_PENDING, 0),
            resolved=counts.get(STATUS_RESOLVED, 0),
            closed=counts.get(STATUS_CLOSED, 0),
        )

    def agent_dashboard(
        self, actor, *, now: datetime | None = None
    ) -> AgentDashboard:
        require_support(actor)
        at = resolve_now(now)
        tickets = self.repos.tickets
        return AgentDashboard(
            total_open=tickets.count(TicketFilters(statuses=OPEN_STATUSES)),
            unassigned=tickets.count(
                TicketFilters(statuses=OPEN_STATUSES, unassigned=True)
            ),
            high_priority=tickets.count(
                TicketFilters(
                    statuses=OPEN_STATUSES, priorities=HIGH_PRIORITIES
                )
            ),
            overdue=tickets.count(
                TicketFilters(statuses=OPEN_STATUSES, due_before=at)
            ),
            first_response_breached=self.repos.reports.count_first_response_breached(
                at, OPEN_STATUSES
            ),
        )

    def admin_report(
        self,
        actor,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        now: datetime | None = None,
    ) -> AdminReport:
        require_admin(actor)
        from_dt = resolve_optional_datetime(date_from)
        to_dt = resolve_optional_datetime(date_to)
        if from_dt is not None and to_dt is not None and from_dt > to_dt:
            raise ValidationError("date_from must not be after date_to")

        reports = self.repos.reports
        metrics = reports.average_times(from_dt, to_dt)
        return AdminReport(
            date_from=from_dt,
            date_to=to_dt,
            generated_at=resolve_now(now),
            volume_by_category=reports.volume_by_category(from_dt, to_dt),
            volume_by_priority=reports.volume_by_priority(from_dt, to_dt),
            average_first_response_minutes=metrics.average_first_response_minutes,
            average_resolution_minutes=metrics.average_resolution_minutes,
            resolved_per_agent=reports.resolved_per_agent(from_dt, to_dt),
        )


def admin_report_csv(report: AdminReport) -> str:
    """Serialize an AdminReport into a simple CSV for the export endpoint."""
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["section", "label", "value"])
    for row in report.volume_by_category:
        label = row.category_name or "Uncategorized"
        writer.writerow(["volume_by_category", label, row.count])
    for row in report.volume_by_priority:
        writer.writerow(["volume_by_priority", row.priority, row.count])
    writer.writerow(
        [
            "average_time_minutes",
            "first_response",
            (
                f"{report.average_first_response_minutes:.2f}"
                if report.average_first_response_minutes is not None
                else ""
            ),
        ]
    )
    writer.writerow(
        [
            "average_time_minutes",
            "resolution",
            (
                f"{report.average_resolution_minutes:.2f}"
                if report.average_resolution_minutes is not None
                else ""
            ),
        ]
    )
    for row in report.resolved_per_agent:
        writer.writerow(
            ["resolved_per_agent", row.agent_name, row.resolved_count]
        )
    return out.getvalue()
