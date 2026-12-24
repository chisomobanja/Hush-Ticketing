"""Attachment validation and metadata persistence.

Actual file bytes/storage (disk, S3, ...) are handled outside the service
layer. The upload route stores the file first and passes its metadata here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import PurePosixPath
from uuid import UUID

from .constants import (
    MAX_ATTACHMENT_BYTES,
    MAX_FILE_NAME_LENGTH,
    STATUS_CLOSED,
)
from .contracts import RepositorySet
from .entities import TicketAttachment
from .errors import (
    ConflictError,
    NotFoundError,
    PermissionDenied,
    ValidationError,
)
from .permissions import (
    can_view_ticket,
    ensure_active,
    is_support,
    require_view_ticket,
)
from .utils import resolve_now

# Extension -> accepted MIME types. Keeping both consistent prevents trivial
# content-type spoofing and rejects executable/script types (e.g. SVG, HTML).
ALLOWED_MIME_BY_EXTENSION: dict[str, frozenset[str]] = {
    ".jpg": frozenset({"image/jpeg"}),
    ".jpeg": frozenset({"image/jpeg"}),
    ".png": frozenset({"image/png"}),
    ".gif": frozenset({"image/gif"}),
    ".webp": frozenset({"image/webp"}),
    ".bmp": frozenset({"image/bmp"}),
    ".pdf": frozenset({"application/pdf"}),
    ".txt": frozenset({"text/plain"}),
    ".log": frozenset({"text/plain", "text/x-log", "application/octet-stream"}),
}


@dataclass(frozen=True)
class AttachmentInput:
    file_name: str
    file_url: str
    mime_type: str
    file_size_bytes: int


def validate_attachment_input(attachment: AttachmentInput) -> AttachmentInput:
    """Validate and normalize attachment metadata; raises ValidationError."""
    if not isinstance(attachment, AttachmentInput):
        raise ValidationError("Attachment metadata is invalid")

    if not isinstance(attachment.file_name, str):
        raise ValidationError("File name is required")
    file_name = attachment.file_name.strip()
    if not file_name:
        raise ValidationError("File name is required")
    if len(file_name) > MAX_FILE_NAME_LENGTH:
        raise ValidationError(
            f"File name must be at most {MAX_FILE_NAME_LENGTH} characters"
        )
    if "/" in file_name or "\\" in file_name or ".." in file_name:
        raise ValidationError("File name must not contain path components")
    if PurePosixPath(file_name).name != file_name:
        raise ValidationError("File name must not contain path components")
    extension = PurePosixPath(file_name).suffix.lower()
    allowed_mimes = ALLOWED_MIME_BY_EXTENSION.get(extension)
    if allowed_mimes is None:
        allowed = ", ".join(sorted(ALLOWED_MIME_BY_EXTENSION))
        raise ValidationError(
            f"File type '{extension or '(none)'}' is not allowed; allowed: {allowed}"
        )

    if not isinstance(attachment.mime_type, str):
        raise ValidationError("MIME type is required")
    mime_type = attachment.mime_type.strip().lower()
    if mime_type not in allowed_mimes:
        raise ValidationError(
            f"MIME type '{mime_type}' does not match allowed types for {extension}"
        )

    size = attachment.file_size_bytes
    if isinstance(size, bool) or not isinstance(size, int):
        raise ValidationError("File size must be an integer number of bytes")
    if size <= 0:
        raise ValidationError("File is empty")
    if size > MAX_ATTACHMENT_BYTES:
        raise ValidationError(
            f"File exceeds the 10 MB limit ({MAX_ATTACHMENT_BYTES} bytes)"
        )

    if not isinstance(attachment.file_url, str) or not attachment.file_url.strip():
        raise ValidationError("File URL is required")

    return AttachmentInput(
        file_name=file_name,
        file_url=attachment.file_url.strip(),
        mime_type=mime_type,
        file_size_bytes=size,
    )


class AttachmentService:
    def __init__(self, repos: RepositorySet) -> None:
        self.repos = repos

    def add_attachment(
        self,
        actor,
        ticket_id: UUID,
        attachment: AttachmentInput,
        *,
        comment_id: UUID | None = None,
        now: datetime | None = None,
    ) -> TicketAttachment:
        ensure_active(actor)
        ticket = self.repos.tickets.get_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError(f"Ticket {ticket_id} was not found")
        require_view_ticket(actor, ticket)
        if ticket.status == STATUS_CLOSED:
            raise ConflictError("Attachments cannot be added to a closed ticket")

        if comment_id is not None:
            comment = self.repos.comments.get_by_id(comment_id)
            if comment is None:
                raise NotFoundError(f"Comment {comment_id} was not found")
            if comment.ticket_id != ticket_id:
                raise ValidationError("Comment does not belong to this ticket")
            if comment.is_internal and not is_support(actor):
                raise PermissionDenied("You do not have access to this comment")

        normalized = validate_attachment_input(attachment)
        entity = TicketAttachment(
            ticket_id=ticket_id,
            comment_id=comment_id,
            uploaded_by=actor.id,
            file_name=normalized.file_name,
            file_url=normalized.file_url,
            mime_type=normalized.mime_type,
            file_size_bytes=normalized.file_size_bytes,
            created_at=resolve_now(now),
        )
        return self.repos.attachments.create(entity)

    def list_attachments(self, actor, ticket_id: UUID) -> list[TicketAttachment]:
        ensure_active(actor)
        ticket = self.repos.tickets.get_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError(f"Ticket {ticket_id} was not found")
        if not can_view_ticket(actor, ticket):
            raise PermissionDenied("You do not have access to this ticket")
        return self.repos.attachments.list_for_ticket(
            ticket_id, include_internal_comments=is_support(actor)
        )
