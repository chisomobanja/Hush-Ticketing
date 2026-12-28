"""Dashboard and admin reporting routes."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from controllers.report_controller import ReportController
from db.database import get_db
from routes.auth_routes import get_current_user

router = APIRouter(prefix="/api", tags=["Reports"])


@router.get("/dashboard/end-user")
def end_user_dashboard(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return ReportController.end_user_dashboard(db, current_user)


@router.get("/dashboard/agent")
def agent_dashboard(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return ReportController.agent_dashboard(db, current_user)


@router.get("/reports/admin")
def admin_report(
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return ReportController.admin_report(
        db, current_user, date_from=date_from, date_to=date_to
    )


@router.get("/reports/admin/export")
def export_admin_report(
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    csv_text = ReportController.export_admin_report(
        db, current_user, date_from=date_from, date_to=date_to
    )
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={
            "Content-Disposition": (
                'attachment; filename="hush-admin-report.csv"'
            )
        },
    )
