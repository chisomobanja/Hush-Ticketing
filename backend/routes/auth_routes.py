from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from controllers.auth_controller import AuthController
from db.database import get_db
from services.auth_service import AuthService

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
security = HTTPBearer()


# --- Request Schemas ---
class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    department: str | None = Field(default=None, max_length=100)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


# --- Auth Dependency for Protected Routes ---
def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return AuthService.verify_access_token(db=db, token=credentials.credentials)
    except PermissionError as err:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(err),
            headers={"WWW-Authenticate": "Bearer"},
        )


# --- Endpoints ---
@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    return AuthController.register(db=db, payload=payload.model_dump())


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    return AuthController.login(db=db, payload=payload.model_dump())


@router.get("/me")
def get_me(current_user: dict = Depends(get_current_user)):
    return AuthController.get_current_profile(current_user=current_user)
