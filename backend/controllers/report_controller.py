"""Dashboard and admin report controller."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from controllers.common import actor_from_current_user, iso, run_read
from repositories.ticket_lifecycle_repositories import TicketLifecycleRepositories
from services.reports import ReportService, admin_report_csv


def serialize_end_user_dashboard(dashboard) -> dict[str, Any]:
    return {
        "open": dashboard.open,
        "in_progress": dashboard.in_progress,
        "pending": dashboard.pending,
        "resolved": dashboard.resolved,
        "closed": dashboard.closed,
        "total": dashboard.total,
    }


def serialize_agent_dashboard(dashboard) -> dict[str, Any]:
    return {
        "total_open": dashboard.total_open,
        "unassigned": dashboard.unassigned,
        "high_priority": dashboard.high_priority,
        "overdue": dashboard.overdue,
        "first_response_breached": dashboard.first_response_breached,
    }


def serialize_admin_report(report) -> dict[str, Any]:
    return {
        "date_from": iso(report.date_from),
        "date_to": iso(report.date_to),
        "generated_at": iso(report.generated_at),
        "volume_by_category": [
            {
                "category_id": row.category_id,
                "category_name": row.category_name,
                "count": row.count,
            }
            for row in report.volume_by_category
        ],
        "volume_by_priority": [
            {"priority": row.priority, "count": row.count}
            for row in report.volume_by_priority
        ],
        "average_first_response_minutes": report.average_first_response_minutes,
        "average_resolution_minutes": report.average_resolution_minutes,
        "resolved_per_agent": [
            {
                "agent_id": str(row.agent_id),
                "agent_name": row.agent_name,
                "resolved_count": row.resolved_count,
            }
            for row in report.resolved_per_agent
        ],
    }


class ReportController:
    @staticmethod
    def end_user_dashboard(db: Any, current_user) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            dashboard = ReportService(repos).end_user_dashboard(actor)
            return serialize_end_user_dashboard(dashboard)

        return run_read(db, action)

    @staticmethod
    def agent_dashboard(db: Any, current_user) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            dashboard = ReportService(repos).agent_dashboard(actor)
            return serialize_agent_dashboard(dashboard)

        return run_read(db, action)

    @staticmethod
    def admin_report(
        db: Any,
        current_user,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            report = ReportService(repos).admin_report(
                actor, date_from=date_from, date_to=date_to
            )
            return serialize_admin_report(report)

        return run_read(db, action)

    @staticmethod
    def export_admin_report(
        db: Any,
        current_user,
        *,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> str:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            report = ReportService(repos).admin_report(
                actor, date_from=date_from, date_to=date_to
            )
            return admin_report_csv(report)

        return run_read(db, action)
