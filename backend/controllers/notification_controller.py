"""Notification controller."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from controllers.common import (
    actor_from_current_user,
    coerce_uuid,
    iso,
    run_read,
    run_write,
    serialize_page,
    serialize_uuid,
)
from repositories.ticket_lifecycle_repositories import TicketLifecycleRepositories
from services.notifications import NotificationService


def serialize_notification(notification) -> dict[str, Any]:
    return {
        "id": str(notification.id),
        "user_id": str(notification.user_id),
        "ticket_id": serialize_uuid(notification.ticket_id),
        "title": notification.title,
        "message": notification.message,
        "is_read": notification.is_read,
        "created_at": iso(notification.created_at),
    }


class NotificationController:
    @staticmethod
    def list_notifications(
        db: Any,
        current_user,
        *,
        unread_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            page_result = NotificationService(repos).list_for_user(
                actor,
                unread_only=bool(unread_only),
                page=page,
                page_size=page_size,
            )
            return serialize_page(page_result, serialize_notification)

        return run_read(db, action)

    @staticmethod
    def unread_count(db: Any, current_user) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            count = NotificationService(repos).unread_count(actor)
            return {"unread_count": count}

        return run_read(db, action)

    @staticmethod
    def mark_read(
        db: Any,
        current_user,
        notification_id: UUID | str,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            notification = NotificationService(repos).mark_read(
                actor, coerce_uuid(notification_id, "notification_id")
            )
            return serialize_notification(notification)

        return run_write(db, action)

    @staticmethod
    def mark_all_read(db: Any, current_user) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            updated = NotificationService(repos).mark_all_read(actor)
            return {"updated": updated}

        return run_write(db, action)
