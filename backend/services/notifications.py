"""In-app notifications."""

from __future__ import annotations

from datetime import datetime
from typing import Iterable
from uuid import UUID

from .constants import MAX_NOTIFICATION_TITLE_LENGTH
from .contracts import Page, RepositorySet
from .entities import Notification
from .errors import NotFoundError, PermissionDenied, ValidationError
from .permissions import ensure_active
from .utils import resolve_now, validate_pagination


class NotificationService:
    def __init__(self, repos: RepositorySet) -> None:
        self.repos = repos

    def create(
        self,
        user_id: UUID,
        title: str,
        message: str,
        *,
        ticket_id: UUID | None = None,
        now: datetime | None = None,
    ) -> Notification:
        """Internal helper used by other services; not exposed to routes directly."""
        if not isinstance(title, str) or not title.strip():
            raise ValidationError("Notification title is required")
        if not isinstance(message, str) or not message.strip():
            raise ValidationError("Notification message is required")
        clean_title = title.strip()[:MAX_NOTIFICATION_TITLE_LENGTH]
        notification = Notification(
            user_id=user_id,
            ticket_id=ticket_id,
            title=clean_title,
            message=message.strip(),
            is_read=False,
            created_at=resolve_now(now),
        )
        return self.repos.notifications.create(notification)

    def create_many(
        self,
        user_ids: Iterable[UUID],
        title: str,
        message: str,
        *,
        ticket_id: UUID | None = None,
        now: datetime | None = None,
    ) -> list[Notification]:
        """Create the same notification for several users, de-duplicating ids."""
        seen: set[UUID] = set()
        created: list[Notification] = []
        at = resolve_now(now)
        for user_id in user_ids:
            if user_id is None or user_id in seen:
                continue
            seen.add(user_id)
            created.append(
                self.create(
                    user_id, title, message, ticket_id=ticket_id, now=at
                )
            )
        return created

    def list_for_user(
        self,
        actor,
        *,
        unread_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[Notification]:
        actor = ensure_active(actor)
        page, page_size = validate_pagination(page, page_size)
        return self.repos.notifications.list_for_user(
            actor.id,
            unread_only=bool(unread_only),
            page=page,
            page_size=page_size,
        )

    def mark_read(self, actor, notification_id: UUID) -> Notification:
        actor = ensure_active(actor)
        notification = self.repos.notifications.get_by_id(notification_id)
        if notification is None:
            raise NotFoundError(f"Notification {notification_id} was not found")
        if notification.user_id != actor.id:
            raise PermissionDenied("This notification belongs to another user")
        if notification.is_read:
            return notification
        notification.is_read = True
        return self.repos.notifications.save(notification)

    def mark_all_read(self, actor) -> int:
        actor = ensure_active(actor)
        return self.repos.notifications.mark_all_read(actor.id)

    def unread_count(self, actor) -> int:
        actor = ensure_active(actor)
        return self.repos.notifications.unread_count(actor.id)
