"""Small shared helpers for time, validation and audit serialization."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Iterable
from uuid import UUID

from .constants import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from .errors import ValidationError


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def resolve_now(now: datetime | None = None) -> datetime:
    """Return an aware UTC datetime (naive values are treated as UTC)."""
    if now is None:
        return utc_now()
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def resolve_optional_datetime(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return resolve_now(value)


def validate_pagination(
    page: int | None = None,
    page_size: int | None = None,
) -> tuple[int, int]:
    if page is None:
        page = 1
    if page_size is None:
        page_size = DEFAULT_PAGE_SIZE
    if isinstance(page, bool) or not isinstance(page, int) or page < 1:
        raise ValidationError("page must be an integer greater than or equal to 1")
    if (
        isinstance(page_size, bool)
        or not isinstance(page_size, int)
        or page_size < 1
        or page_size > MAX_PAGE_SIZE
    ):
        raise ValidationError(
            f"page_size must be an integer between 1 and {MAX_PAGE_SIZE}"
        )
    return page, page_size


def normalize_choice(value: Any, allowed: Iterable[str], field_name: str) -> str:
    """Validate a string enum value, returning the normalized lowercase form."""
    allowed_tuple = tuple(allowed)
    if not isinstance(value, str):
        raise ValidationError(
            f"{field_name} must be one of: {', '.join(allowed_tuple)}"
        )
    normalized = value.strip().lower()
    if normalized not in allowed_tuple:
        raise ValidationError(
            f"{field_name} must be one of: {', '.join(allowed_tuple)}"
        )
    return normalized


def require_text(value: Any, field_name: str, *, max_length: int | None = None) -> str:
    """Validate a required non-blank string and return it stripped."""
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} is required")
    cleaned = value.strip()
    if not cleaned:
        raise ValidationError(f"{field_name} is required")
    if max_length is not None and len(cleaned) > max_length:
        raise ValidationError(f"{field_name} must be at most {max_length} characters")
    return cleaned


def optional_text(value: Any, field_name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a string")
    cleaned = value.strip()
    return cleaned or None


def stringify_history_value(value: Any) -> str | None:
    """Serialize a field value for ticket_history.old_value/new_value."""
    if value is None:
        return None
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Enum):
        return str(value.value)
    return str(value)
