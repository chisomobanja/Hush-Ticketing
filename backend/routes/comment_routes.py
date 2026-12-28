"""Ticket comment routes (public replies and internal notes)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status as http_status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from controllers.comment_controller import CommentController
from db.database import get_db
from routes.auth_routes import get_current_user

router = APIRouter(prefix="/api/tickets", tags=["Comments"])


class CommentCreateRequest(BaseModel):
    body: str = Field(..., min_length=1)
    is_internal: bool = False


@router.get("/{ticket_id}/comments")
def list_comments(
    ticket_id: UUID,
    page: int = Query(default=1),
    page_size: int = Query(default=20),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return CommentController.list_comments(
        db,
        current_user,
        ticket_id,
        page=page,
        page_size=page_size,
    )


@router.post("/{ticket_id}/comments", status_code=http_status.HTTP_201_CREATED)
def add_comment(
    ticket_id: UUID,
    payload: CommentCreateRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return CommentController.add_comment(
        db, current_user, ticket_id, payload.model_dump()
    )
