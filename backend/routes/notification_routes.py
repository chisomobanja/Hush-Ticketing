"""In-app notification routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from controllers.notification_controller import NotificationController
from db.database import get_db
from routes.auth_routes import get_current_user

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


@router.get("")
def list_notifications(
    unread_only: bool = Query(default=False),
    page: int = Query(default=1),
    page_size: int = Query(default=20),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return NotificationController.list_notifications(
        db,
        current_user,
        unread_only=unread_only,
        page=page,
        page_size=page_size,
    )


@router.get("/unread-count")
def unread_count(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return NotificationController.unread_count(db, current_user)


@router.post("/read-all")
def mark_all_read(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return NotificationController.mark_all_read(db, current_user)


@router.post("/{notification_id}/read")
def mark_read(
    notification_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return NotificationController.mark_read(db, current_user, notification_id)
