"""Administrative user-management helpers (auth/passwords are out of scope)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from .constants import ROLE_ADMIN, ROLES
from .contracts import Page, RepositorySet
from .entities import User
from .errors import ConflictError, NotFoundError, ValidationError
from .permissions import ensure_active, require_admin
from .utils import normalize_choice, resolve_now, validate_pagination


class UserService:
    def __init__(self, repos: RepositorySet) -> None:
        self.repos = repos

    def list_users(
        self,
        actor,
        *,
        role: str | None = None,
        is_active: bool | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Page[User]:
        require_admin(actor)
        page, page_size = validate_pagination(page, page_size)
        normalized_role = None
        if role is not None:
            normalized_role = normalize_choice(role, ROLES, "role")
        if is_active is not None and not isinstance(is_active, bool):
            raise ValidationError("is_active must be a boolean")
        return self.repos.users.list(
            role=normalized_role,
            is_active=is_active,
            page=page,
            page_size=page_size,
        )

    def get_user(self, actor, user_id: UUID) -> User:
        actor = ensure_active(actor)
        if actor.id != user_id:
            require_admin(actor)
        user = self.repos.users.get_by_id(user_id)
        if user is None:
            raise NotFoundError(f"User {user_id} was not found")
        return user

    def update_role(
        self,
        actor,
        user_id: UUID,
        role: str,
        *,
        now: datetime | None = None,
    ) -> User:
        require_admin(actor)
        normalized_role = normalize_choice(role, ROLES, "role")
        user = self.repos.users.get_by_id(user_id)
        if user is None:
            raise NotFoundError(f"User {user_id} was not found")
        if user.id == actor.id and normalized_role != ROLE_ADMIN:
            raise ConflictError("Administrators cannot remove their own admin role")
        if user.role == normalized_role:
            return user
        user.role = normalized_role
        user.updated_at = resolve_now(now)
        return self.repos.users.save(user)

    def set_active(
        self,
        actor,
        user_id: UUID,
        is_active: bool,
        *,
        now: datetime | None = None,
    ) -> User:
        require_admin(actor)
        if not isinstance(is_active, bool):
            raise ValidationError("is_active must be a boolean")
        user = self.repos.users.get_by_id(user_id)
        if user is None:
            raise NotFoundError(f"User {user_id} was not found")
        if user.id == actor.id and not is_active:
            raise ConflictError("Administrators cannot deactivate their own account")
        if user.is_active == is_active:
            return user
        user.is_active = is_active
        user.updated_at = resolve_now(now)
        return self.repos.users.save(user)
