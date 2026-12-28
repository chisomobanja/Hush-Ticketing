"""Shared helpers for HTTP controllers."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, TypeVar
from uuid import UUID

from services.entities import User
from services.errors import (
    ConfigurationError,
    ConflictError,
    InvalidTransition,
    NotFoundError,
    PermissionDenied,
    ServiceError,
    ValidationError,
)

T = TypeVar("T")


def service_error_to_http(err: ServiceError) -> tuple[int, str]:
    if isinstance(err, ValidationError):
        return 400, str(err)
    if isinstance(err, PermissionDenied):
        return 403, str(err)
    if isinstance(err, NotFoundError):
        return 404, str(err)
    if isinstance(err, (InvalidTransition, ConflictError)):
        return 409, str(err)
    if isinstance(err, ConfigurationError):
        return 500, str(err)
    return 500, str(err)


def raise_http(err: ServiceError) -> None:
    from fastapi import HTTPException

    status_code, detail = service_error_to_http(err)
    raise HTTPException(status_code=status_code, detail=detail)


def run_write(db: Any, callback: Callable[[], T]) -> T:
    try:
        result = callback()
        db.commit()
        return result
    except ServiceError as err:
        db.rollback()
        raise_http(err)
        raise
    except Exception:
        db.rollback()
        raise


def run_read(db: Any, callback: Callable[[], T]) -> T:
    try:
        return callback()
    except ServiceError as err:
        db.rollback()
        raise_http(err)
        raise


def coerce_uuid(value: UUID | str, field_name: str) -> UUID:
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValidationError(f"{field_name} must be a valid UUID") from exc


def coerce_optional_uuid(
    value: UUID | str | None, field_name: str
) -> UUID | None:
    if value is None:
        return None
    return coerce_uuid(value, field_name)


def actor_from_current_user(current_user: User | dict[str, Any]) -> User:
    if isinstance(current_user, User):
        return current_user
    try:
        user_id = UUID(str(current_user["id"]))
    except (KeyError, ValueError, TypeError) as exc:
        raise ValidationError("Authenticated user has an invalid id") from exc
    return User(
        id=user_id,
        full_name=str(current_user.get("full_name") or ""),
        email=str(current_user.get("email") or ""),
        role=str(current_user.get("role") or ""),
        department=current_user.get("department"),
        is_active=bool(current_user.get("is_active", True)),
    )


def iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def serialize_uuid(value: UUID | None) -> str | None:
    return str(value) if value is not None else None


def serialize_page(
    page: Any,
    serializer: Callable[[Any], dict[str, Any]],
) -> dict[str, Any]:
    return {
        "items": [serializer(item) for item in page.items],
        "total": page.total,
        "page": page.page,
        "page_size": page.page_size,
        "total_pages": page.total_pages,
        "has_next": page.has_next,
        "has_previous": page.has_previous,
    }
