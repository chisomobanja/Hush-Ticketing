"""Admin management of ticket categories and SLA policies."""

from __future__ import annotations

from datetime import datetime

from .constants import MAX_CATEGORY_NAME_LENGTH, PRIORITIES
from .contracts import RepositorySet
from .entities import Category, SlaPolicy
from .errors import ConflictError, NotFoundError, ValidationError
from .permissions import (
    ensure_active,
    is_support,
    require_admin,
    require_support,
)
from .utils import (
    normalize_choice,
    optional_text,
    require_text,
    resolve_now,
)


class CategoryService:
    def __init__(self, repos: RepositorySet) -> None:
        self.repos = repos

    def list_categories(self, actor, *, active_only: bool = False) -> list[Category]:
        actor = ensure_active(actor)
        if not is_support(actor):
            active_only = True
        return self.repos.categories.list(active_only=bool(active_only))

    def create_category(
        self,
        actor,
        name: str,
        description: str | None = None,
        *,
        now: datetime | None = None,
    ) -> Category:
        require_admin(actor)
        clean_name = require_text(
            name, "Category name", max_length=MAX_CATEGORY_NAME_LENGTH
        )
        if self.repos.categories.get_by_name(clean_name) is not None:
            raise ConflictError(f"Category '{clean_name}' already exists")
        category = Category(
            name=clean_name,
            description=optional_text(description, "Description"),
            is_active=True,
            created_at=resolve_now(now),
        )
        return self.repos.categories.create(category)

    def update_category(
        self,
        actor,
        category_id: int,
        *,
        name: str | None = None,
        description: str | None = None,
        is_active: bool | None = None,
    ) -> Category:
        require_admin(actor)
        category = self.repos.categories.get_by_id(category_id)
        if category is None:
            raise NotFoundError(f"Category {category_id} was not found")

        if name is None and description is None and is_active is None:
            raise ValidationError("No fields to update were provided")

        if name is not None:
            clean_name = require_text(
                name, "Category name", max_length=MAX_CATEGORY_NAME_LENGTH
            )
            existing = self.repos.categories.get_by_name(clean_name)
            if existing is not None and existing.id != category.id:
                raise ConflictError(f"Category '{clean_name}' already exists")
            category.name = clean_name

        if description is not None:
            category.description = optional_text(description, "Description")

        if is_active is not None:
            if not isinstance(is_active, bool):
                raise ValidationError("is_active must be a boolean")
            category.is_active = is_active

        return self.repos.categories.save(category)


class SlaPolicyService:
    def __init__(self, repos: RepositorySet) -> None:
        self.repos = repos

    def list_policies(self, actor) -> list[SlaPolicy]:
        require_support(actor)
        return self.repos.sla_policies.list()

    def upsert_policy(
        self,
        actor,
        priority: str,
        first_response_minutes: int,
        resolution_minutes: int,
        *,
        now: datetime | None = None,
    ) -> SlaPolicy:
        require_admin(actor)
        normalized = normalize_choice(priority, PRIORITIES, "priority")
        self._validate_minutes(
            first_response_minutes, "first_response_minutes"
        )
        self._validate_minutes(resolution_minutes, "resolution_minutes")

        at = resolve_now(now)
        policy = self.repos.sla_policies.get_by_priority(normalized)
        if policy is None:
            policy = SlaPolicy(
                priority=normalized,
                first_response_minutes=first_response_minutes,
                resolution_minutes=resolution_minutes,
                updated_at=at,
            )
            return self.repos.sla_policies.create(policy)

        policy.first_response_minutes = first_response_minutes
        policy.resolution_minutes = resolution_minutes
        policy.updated_at = at
        return self.repos.sla_policies.save(policy)

    @staticmethod
    def _validate_minutes(value: int, field_name: str) -> None:
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValidationError(
                f"{field_name} must be a positive integer number of minutes"
            )
