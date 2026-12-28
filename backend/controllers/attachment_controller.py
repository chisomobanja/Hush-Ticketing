"""Attachment upload/listing controller with local disk storage."""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any
from uuid import UUID, uuid4

from controllers.common import (
    actor_from_current_user,
    coerce_optional_uuid,
    coerce_uuid,
    iso,
    run_read,
    run_write,
    serialize_uuid,
)
from repositories.ticket_lifecycle_repositories import TicketLifecycleRepositories
from services.attachments import (
    ALLOWED_MIME_BY_EXTENSION,
    AttachmentInput,
    AttachmentService,
    validate_attachment_input,
)
UPLOADS_DIR = Path(__file__).resolve().parents[1] / "uploads"


def ensure_uploads_dir() -> Path:
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    return UPLOADS_DIR


def resolve_mime_type(file_name: str, mime_type: str) -> str:
    """Normalize browser MIME types, inferring from extension when generic."""
    normalized = (mime_type or "").strip().lower()
    extension = PurePosixPath(file_name or "").suffix.lower()
    allowed = ALLOWED_MIME_BY_EXTENSION.get(extension)
    if not allowed:
        return normalized
    if normalized in allowed:
        return normalized
    if normalized and normalized != "application/octet-stream":
        return normalized
    preferred = sorted(
        allowed, key=lambda item: item == "application/octet-stream"
    )
    return preferred[0]


def serialize_attachment(attachment) -> dict[str, Any]:
    return {
        "id": str(attachment.id),
        "ticket_id": str(attachment.ticket_id),
        "comment_id": serialize_uuid(attachment.comment_id),
        "uploaded_by": str(attachment.uploaded_by),
        "file_name": attachment.file_name,
        "file_url": attachment.file_url,
        "mime_type": attachment.mime_type,
        "file_size_bytes": attachment.file_size_bytes,
        "created_at": iso(attachment.created_at),
    }


class AttachmentController:
    @staticmethod
    def upload_attachment(
        db: Any,
        current_user,
        ticket_id: UUID | str,
        *,
        file_name: str,
        mime_type: str,
        data: bytes,
        comment_id: UUID | str | None = None,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            clean_ticket_id = coerce_uuid(ticket_id, "ticket_id")
            clean_comment_id = coerce_optional_uuid(comment_id, "comment_id")
            size = len(data) if isinstance(data, (bytes, bytearray)) else 0
            raw_input = AttachmentInput(
                file_name=file_name or "",
                file_url="/uploads/pending",
                mime_type=resolve_mime_type(file_name or "", mime_type),
                file_size_bytes=size,
            )
            validated = validate_attachment_input(raw_input)

            suffix = PurePosixPath(validated.file_name).suffix.lower()
            stored_name = f"{uuid4().hex}{suffix}"
            uploads_dir = ensure_uploads_dir()
            destination = uploads_dir / stored_name
            destination.write_bytes(bytes(data))
            try:
                repos = TicketLifecycleRepositories(db)
                attachment_input = AttachmentInput(
                    file_name=validated.file_name,
                    file_url=f"/uploads/{stored_name}",
                    mime_type=validated.mime_type,
                    file_size_bytes=size,
                )
                attachment = AttachmentService(repos).add_attachment(
                    actor,
                    clean_ticket_id,
                    attachment_input,
                    comment_id=clean_comment_id,
                )
                return serialize_attachment(attachment)
            except Exception:
                try:
                    destination.unlink(missing_ok=True)
                except OSError:
                    pass
                raise

        return run_write(db, action)

    @staticmethod
    def list_attachments(
        db: Any,
        current_user,
        ticket_id: UUID | str,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            attachments = AttachmentService(repos).list_attachments(
                actor, coerce_uuid(ticket_id, "ticket_id")
            )
            return {"items": [serialize_attachment(a) for a in attachments]}

        return run_read(db, action)
