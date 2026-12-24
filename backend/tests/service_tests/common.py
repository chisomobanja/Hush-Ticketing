"""Shared fixtures for service tests."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from services.constants import (
    PRIORITY_CRITICAL,
    PRIORITY_HIGH,
    PRIORITY_LOW,
    PRIORITY_MEDIUM,
    ROLE_ADMIN,
    ROLE_AGENT,
    ROLE_END_USER,
)
from services.entities import Category, SlaPolicy, User

from .fakes import FakeRepositories

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)


def make_user(
    name: str,
    role: str = ROLE_END_USER,
    *,
    active: bool = True,
    email: str | None = None,
) -> User:
    return User(
        full_name=name,
        email=email or f"{name.lower().replace(' ', '.')}.{uuid4().hex[:6]}@example.com",
        role=role,
        is_active=active,
    )


def seed() -> tuple[FakeRepositories, SimpleNamespace]:
    repos = FakeRepositories()

    admin = repos.users.add(make_user("Ada Admin", ROLE_ADMIN))
    agent = repos.users.add(make_user("Gabe Agent", ROLE_AGENT))
    agent2 = repos.users.add(make_user("Gina Agent", ROLE_AGENT))
    requester = repos.users.add(make_user("Rita Requester", ROLE_END_USER))
    requester2 = repos.users.add(make_user("Rex Requester", ROLE_END_USER))
    inactive_agent = repos.users.add(
        make_user("Ian Inactive", ROLE_AGENT, active=False)
    )

    hardware = repos.categories.create(
        Category(name="Hardware", description="Laptops, printers, etc.")
    )
    software = repos.categories.create(
        Category(name="Software", description="Applications and licenses")
    )
    inactive_category = repos.categories.create(
        Category(name="Retired", is_active=False)
    )

    for priority, first, resolution in (
        (PRIORITY_CRITICAL, 30, 120),
        (PRIORITY_HIGH, 60, 240),
        (PRIORITY_MEDIUM, 120, 480),
        (PRIORITY_LOW, 240, 1440),
    ):
        repos.sla_policies.create(
            SlaPolicy(
                priority=priority,
                first_response_minutes=first,
                resolution_minutes=resolution,
            )
        )

    ctx = SimpleNamespace(
        admin=admin,
        agent=agent,
        agent2=agent2,
        requester=requester,
        requester2=requester2,
        inactive_agent=inactive_agent,
        hardware=hardware,
        software=software,
        inactive_category=inactive_category,
    )
    return repos, ctx
