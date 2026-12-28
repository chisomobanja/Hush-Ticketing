import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

import jwt
from dotenv import load_dotenv
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from repositories.user_repository import UserRepository

_BACKEND_ENV = Path(__file__).resolve().parents[1] / ".env"
_ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=_ROOT_ENV)
load_dotenv(dotenv_path=_BACKEND_ENV)

password_hasher = PasswordHash.recommended()

JWT_SECRET = os.getenv("JWT_SECRET", "change_this_to_a_secure_random_secret")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24
VALID_ROLES = ("end_user", "agent", "admin")


class AuthService:
    @staticmethod
    def register_user(
        db: Session,
        full_name: str,
        email: str,
        password: str,
        department: str | None = None,
        role: str = "end_user",
    ) -> dict:
        clean_name = full_name.strip()
        if not clean_name:
            raise ValueError("Full name is required.")
        if role not in VALID_ROLES:
            raise ValueError(f"Role must be one of: {', '.join(VALID_ROLES)}")

        existing = UserRepository.find_by_email(db, email)
        if existing:
            raise ValueError("An account with this email already exists.")

        hashed = password_hasher.hash(password)
        return UserRepository.create_user(
            db=db,
            full_name=clean_name,
            email=email.strip().lower(),
            password_hash=hashed,
            department=department.strip() if department else None,
            role=role,
        )

    @staticmethod
    def authenticate_user(db: Session, email: str, password: str) -> dict:
        user = UserRepository.find_by_email(db, email.strip().lower())
        if not user or not password_hasher.verify(password, user["password_hash"]):
            raise PermissionError("Invalid email or password.")

        if not user["is_active"]:
            raise PermissionError("This account has been deactivated.")

        expires_at = datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
        token_payload = {
            "sub": str(user["id"]),
            "email": user["email"],
            "role": user["role"],
            "exp": expires_at,
        }
        access_token = jwt.encode(token_payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

        return {
            "access_token": access_token,
            "user": {
                "id": str(user["id"]),
                "full_name": user["full_name"],
                "email": user["email"],
                "role": user["role"],
                "department": user.get("department"),
            },
        }

    @staticmethod
    def verify_access_token(db: Session, token: str) -> dict:
        try:
            payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        except jwt.PyJWTError:
            raise PermissionError("Invalid or expired authentication token.")

        try:
            user_id = UUID(str(payload.get("sub")))
        except (ValueError, TypeError):
            raise PermissionError("Invalid or expired authentication token.")

        user = UserRepository.find_by_id(db, user_id)
        if not user or not user["is_active"]:
            raise PermissionError("User account not found or inactive.")

        return {
            "id": str(user["id"]),
            "full_name": user["full_name"],
            "email": user["email"],
            "role": user["role"],
            "department": user.get("department"),
        }
