"""Ticket lifecycle API routes.

All endpoints require authentication via the existing auth dependency and
delegate business rules to ``TicketController`` / ``TicketService``.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status as http_status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from controllers.ticket_controller import TicketController
from db.database import get_db
from routes.auth_routes import get_current_user

router = APIRouter(prefix="/api/tickets", tags=["Tickets"])


class TicketCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field(..., min_length=1)
    category_id: int
    priority: str | None = None


class TicketUpdateRequest(BaseModel):
    priority: str | None = None
    category_id: int | None = None


class TicketAssignRequest(BaseModel):
    agent_id: UUID


class TicketStatusUpdateRequest(BaseModel):
    status: str = Field(..., min_length=1)


class TicketRateRequest(BaseModel):
    rating: int
    feedback: str | None = None


@router.post("/auto-close")
def auto_close_tickets(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return TicketController.auto_close_tickets(db, current_user)


@router.post("", status_code=http_status.HTTP_201_CREATED)
def create_ticket(
    payload: TicketCreateRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return TicketController.create_ticket(
        db, current_user, payload.model_dump()
    )


@router.get("")
def list_tickets(
    search: str | None = Query(default=None),
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    category_id: int | None = Query(default=None),
    assigned_agent_id: UUID | None = Query(default=None),
    unassigned_only: bool = Query(default=False),
    overdue_only: bool = Query(default=False),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    page: int = Query(default=1),
    page_size: int = Query(default=20),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return TicketController.list_tickets(
        db,
        current_user,
        search=search,
        status=status,
        priority=priority,
        category_id=category_id,
        assigned_agent_id=assigned_agent_id,
        unassigned_only=unassigned_only,
        overdue_only=overdue_only,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )


@router.get("/{ticket_id}")
def get_ticket(
    ticket_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return TicketController.get_ticket(db, current_user, ticket_id)


@router.get("/{ticket_id}/actions")
def get_ticket_actions(
    ticket_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return TicketController.get_ticket_actions(db, current_user, ticket_id)


@router.get("/{ticket_id}/history")
def get_ticket_history(
    ticket_id: UUID,
    page: int = Query(default=1),
    page_size: int = Query(default=20),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return TicketController.get_ticket_history(
        db,
        current_user,
        ticket_id,
        page=page,
        page_size=page_size,
    )


@router.patch("/{ticket_id}")
def update_ticket(
    ticket_id: UUID,
    payload: TicketUpdateRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return TicketController.update_ticket(
        db, current_user, ticket_id, payload.model_dump()
    )


@router.post("/{ticket_id}/claim")
def claim_ticket(
    ticket_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return TicketController.claim_ticket(db, current_user, ticket_id)


@router.post("/{ticket_id}/assign")
def assign_ticket(
    ticket_id: UUID,
    payload: TicketAssignRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return TicketController.assign_ticket(
        db, current_user, ticket_id, payload.agent_id
    )


@router.patch("/{ticket_id}/status")
def update_status(
    ticket_id: UUID,
    payload: TicketStatusUpdateRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return TicketController.update_status(
        db, current_user, ticket_id, payload.status
    )


@router.post("/{ticket_id}/resolve")
def resolve_ticket(
    ticket_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return TicketController.resolve_ticket(db, current_user, ticket_id)


@router.post("/{ticket_id}/close")
def close_ticket(
    ticket_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return TicketController.close_ticket(db, current_user, ticket_id)


@router.post("/{ticket_id}/confirm-resolution")
def confirm_resolution(
    ticket_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return TicketController.confirm_resolution(db, current_user, ticket_id)


@router.post("/{ticket_id}/reopen")
def reopen_ticket(
    ticket_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return TicketController.reopen_ticket(db, current_user, ticket_id)


@router.post("/{ticket_id}/rate")
def rate_ticket(
    ticket_id: UUID,
    payload: TicketRateRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return TicketController.rate_ticket(
        db, current_user, ticket_id, payload.model_dump()
    )
