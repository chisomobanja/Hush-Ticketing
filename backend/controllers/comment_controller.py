"""Ticket comment thread controller."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from controllers.attachment_controller import serialize_attachment
from controllers.common import (
    actor_from_current_user,
    coerce_uuid,
    iso,
    run_read,
    run_write,
    serialize_page,
)
from repositories.ticket_lifecycle_repositories import TicketLifecycleRepositories
from services.comments import CommentService


def serialize_comment(comment, *, author_name: str | None = None) -> dict[str, Any]:
    return {
        "id": str(comment.id),
        "ticket_id": str(comment.ticket_id),
        "author_id": str(comment.author_id),
        "author_name": author_name,
        "body": comment.body,
        "is_internal": comment.is_internal,
        "created_at": iso(comment.created_at),
        "updated_at": iso(comment.updated_at),
    }


class CommentController:
    @staticmethod
    def list_comments(
        db: Any,
        current_user,
        ticket_id: UUID | str,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            clean_ticket_id = coerce_uuid(ticket_id, "ticket_id")
            repos = TicketLifecycleRepositories(db)
            service = CommentService(repos)
            result = service.list_comments(
                actor,
                clean_ticket_id,
                page=page,
                page_size=page_size,
            )
            attachments = service.attachments.list_attachments(
                actor, clean_ticket_id
            )
            by_comment: dict[UUID, list[dict[str, Any]]] = {}
            for attachment in attachments:
                if attachment.comment_id is not None:
                    by_comment.setdefault(attachment.comment_id, []).append(
                        serialize_attachment(attachment)
                    )

            author_names: dict[UUID, str] = {}
            for comment in result.items:
                if comment.author_id not in author_names:
                    user = repos.users.get_by_id(comment.author_id)
                    author_names[comment.author_id] = (
                        user.full_name if user is not None else "Unknown user"
                    )

            def serialize_with_attachments(comment):
                payload = serialize_comment(
                    comment, author_name=author_names.get(comment.author_id)
                )
                payload["attachments"] = by_comment.get(comment.id, [])
                return payload

            return serialize_page(result, serialize_with_attachments)

        return run_read(db, action)

    @staticmethod
    def add_comment(
        db: Any,
        current_user,
        ticket_id: UUID | str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            comment = CommentService(repos).add_comment(
                actor,
                coerce_uuid(ticket_id, "ticket_id"),
                payload.get("body"),
                is_internal=bool(payload.get("is_internal", False)),
            )
            result = serialize_comment(comment, author_name=actor.full_name)
            result["attachments"] = []
            return result

        return run_write(db, action)
