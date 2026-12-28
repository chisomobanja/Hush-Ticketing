"""Admin user management routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status as http_status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from controllers.user_controller import UserController
from db.database import get_db
from routes.auth_routes import get_current_user

router = APIRouter(prefix="/api/users", tags=["Users"])


class UserCreateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    department: str | None = Field(default=None, max_length=100)
    role: str = "end_user"


class UserUpdateRequest(BaseModel):
    role: str | None = None
    is_active: bool | None = None


@router.get("")
def list_users(
    role: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    page: int = Query(default=1),
    page_size: int = Query(default=20),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return UserController.list_users(
        db,
        current_user,
        role=role,
        is_active=is_active,
        page=page,
        page_size=page_size,
    )


@router.post("", status_code=http_status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return UserController.create_user(db, current_user, payload.model_dump())


@router.get("/{user_id}")
def get_user(
    user_id: UUID,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return UserController.get_user(db, current_user, user_id)


@router.patch("/{user_id}")
def update_user(
    user_id: UUID,
    payload: UserUpdateRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return UserController.update_user(
        db, current_user, user_id, payload.model_dump(exclude_unset=True)
    )
