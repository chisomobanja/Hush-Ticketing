"""Ticket attachment routes with local disk uploads."""

from __future__ import annotations

from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    UploadFile,
    status as http_status,
)
from sqlalchemy.orm import Session

from controllers.attachment_controller import AttachmentController
from db.database import get_db
from routes.auth_routes import get_current_user
from services.constants import MAX_ATTACHMENT_BYTES

router = APIRouter(prefix="/api/tickets", tags=["Attachments"])


@router.get("/{ticket_id}/attachments")
def list_attachments(
    ticket_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return AttachmentController.list_attachments(db, current_user, ticket_id)


@router.post(
    "/{ticket_id}/attachments", status_code=http_status.HTTP_201_CREATED
)
async def upload_attachment(
    ticket_id: UUID,
    file: UploadFile = File(...),
    comment_id: UUID | None = Form(default=None),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = await file.read(MAX_ATTACHMENT_BYTES + 1)
    await file.close()
    return AttachmentController.upload_attachment(
        db,
        current_user,
        ticket_id,
        file_name=file.filename or "",
        mime_type=file.content_type or "",
        data=data,
        comment_id=comment_id,
    )
