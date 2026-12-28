"""Category and SLA policy routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status as http_status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from controllers.catalog_controller import CatalogController
from db.database import get_db
from routes.auth_routes import get_current_user

router = APIRouter(prefix="/api", tags=["Catalog"])


class CategoryCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    description: str | None = None


class CategoryUpdateRequest(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    description: str | None = None
    is_active: bool | None = None


class SlaPolicyUpdateRequest(BaseModel):
    first_response_minutes: int = Field(..., ge=1)
    resolution_minutes: int = Field(..., ge=1)


@router.get("/categories")
def list_categories(
    active_only: bool = Query(default=False),
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return CatalogController.list_categories(
        db, current_user, active_only=active_only
    )


@router.post("/categories", status_code=http_status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreateRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return CatalogController.create_category(
        db, current_user, payload.model_dump()
    )


@router.patch("/categories/{category_id}")
def update_category(
    category_id: int,
    payload: CategoryUpdateRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return CatalogController.update_category(
        db, current_user, category_id, payload.model_dump(exclude_unset=True)
    )


@router.get("/sla-policies")
def list_sla_policies(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return CatalogController.list_sla_policies(db, current_user)


@router.put("/sla-policies/{priority}")
def upsert_sla_policy(
    priority: str,
    payload: SlaPolicyUpdateRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return CatalogController.upsert_sla_policy(
        db, current_user, priority, payload.model_dump()
    )
