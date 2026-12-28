"""Admin user management controller."""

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
)
from repositories.ticket_lifecycle_repositories import TicketLifecycleRepositories
from services.auth_service import AuthService
from services.errors import ValidationError
from services.users import UserService


def serialize_user(user) -> dict[str, Any]:
    if isinstance(user, dict):
        return {
            "id": str(user["id"]),
            "full_name": user["full_name"],
            "email": user["email"],
            "role": user["role"],
            "department": user.get("department"),
            "is_active": user.get("is_active", True),
            "created_at": iso(user.get("created_at")),
            "updated_at": iso(user.get("updated_at")),
        }
    return {
        "id": str(user.id),
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "department": user.department,
        "is_active": user.is_active,
        "created_at": iso(user.created_at),
        "updated_at": iso(user.updated_at),
    }


class UserController:
    @staticmethod
    def list_users(
        db: Any,
        current_user,
        *,
        role: str | None = None,
        is_active: bool | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            result = UserService(repos).list_users(
                actor,
                role=role,
                is_active=is_active,
                page=page,
                page_size=page_size,
            )
            return serialize_page(result, serialize_user)

        return run_read(db, action)

    @staticmethod
    def get_user(
        db: Any,
        current_user,
        user_id: UUID | str,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            user = UserService(repos).get_user(
                actor, coerce_uuid(user_id, "user_id")
            )
            return serialize_user(user)

        return run_read(db, action)

    @staticmethod
    def create_user(
        db: Any,
        current_user,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            UserService(repos).list_users(actor, page=1, page_size=1)
            try:
                created = AuthService.register_user(
                    db=db,
                    full_name=payload.get("full_name", ""),
                    email=payload.get("email", ""),
                    password=payload.get("password", ""),
                    department=payload.get("department"),
                    role=str(payload.get("role") or "end_user"),
                )
            except ValueError as exc:
                raise ValidationError(str(exc)) from exc
            return serialize_user(created)

        return run_write(db, action)

    @staticmethod
    def update_user(
        db: Any,
        current_user,
        user_id: UUID | str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            service = UserService(repos)
            clean_id = coerce_uuid(user_id, "user_id")
            role = payload.get("role")
            is_active = payload.get("is_active")
            if role is None and is_active is None:
                raise ValidationError("No fields to update were provided")
            if role is not None:
                service.update_role(actor, clean_id, role)
            if is_active is not None:
                service.set_active(actor, clean_id, is_active)
            user = service.get_user(actor, clean_id)
            return serialize_user(user)

        return run_write(db, action)
