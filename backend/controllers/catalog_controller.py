"""Categories and SLA policy controller."""

from __future__ import annotations

from typing import Any

from controllers.common import (
    actor_from_current_user,
    iso,
    run_read,
    run_write,
)
from repositories.ticket_lifecycle_repositories import TicketLifecycleRepositories
from services.catalog import CategoryService, SlaPolicyService


def serialize_category(category) -> dict[str, Any]:
    return {
        "id": category.id,
        "name": category.name,
        "description": category.description,
        "is_active": category.is_active,
        "created_at": iso(category.created_at),
    }


def serialize_sla_policy(policy) -> dict[str, Any]:
    return {
        "id": policy.id,
        "priority": policy.priority,
        "first_response_minutes": policy.first_response_minutes,
        "resolution_minutes": policy.resolution_minutes,
        "updated_at": iso(policy.updated_at),
    }


class CatalogController:
    @staticmethod
    def list_categories(
        db: Any,
        current_user,
        *,
        active_only: bool = False,
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            categories = CategoryService(repos).list_categories(
                actor, active_only=bool(active_only)
            )
            return {"items": [serialize_category(c) for c in categories]}

        return run_read(db, action)

    @staticmethod
    def create_category(
        db: Any,
        current_user,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            category = CategoryService(repos).create_category(
                actor,
                payload.get("name"),
                payload.get("description"),
            )
            return serialize_category(category)

        return run_write(db, action)

    @staticmethod
    def update_category(
        db: Any,
        current_user,
        category_id: int,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            category = CategoryService(repos).update_category(
                actor,
                category_id,
                name=payload.get("name"),
                description=payload.get("description"),
                is_active=payload.get("is_active"),
            )
            return serialize_category(category)

        return run_write(db, action)

    @staticmethod
    def list_sla_policies(db: Any, current_user) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            policies = SlaPolicyService(repos).list_policies(actor)
            return {"items": [serialize_sla_policy(p) for p in policies]}

        return run_read(db, action)

    @staticmethod
    def upsert_sla_policy(
        db: Any,
        current_user,
        priority: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        def action():
            actor = actor_from_current_user(current_user)
            repos = TicketLifecycleRepositories(db)
            policy = SlaPolicyService(repos).upsert_policy(
                actor,
                priority,
                payload.get("first_response_minutes"),
                payload.get("resolution_minutes"),
            )
            return serialize_sla_policy(policy)

        return run_write(db, action)
