from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from services.auth_service import AuthService


class AuthController:
    @staticmethod
    def register(db: Session, payload: dict) -> dict:
        """Handle user registration requests."""
        try:
            user = AuthService.register_user(
                db=db,
                full_name=payload["full_name"],
                email=payload["email"],
                password=payload["password"],
                department=payload.get("department"),
            )
            return {
                "message": "User registered successfully",
                "user": {
                    "id": str(user["id"]),
                    "full_name": user["full_name"],
                    "email": user["email"],
                    "role": user["role"],
                    "department": user.get("department"),
                },
            }
        except ValueError as err:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(err),
            )

    @staticmethod
    def login(db: Session, payload: dict) -> dict:
        """Handle user login and return a JWT access token."""
        try:
            auth_data = AuthService.authenticate_user(
                db=db,
                email=payload["email"],
                password=payload["password"],
            )
            return {
                "message": "Login successful",
                "access_token": auth_data["access_token"],
                "token_type": "bearer",
                "user": auth_data["user"],
            }
        except PermissionError as err:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(err),
                headers={"WWW-Authenticate": "Bearer"},
            )

    @staticmethod
    def get_current_profile(current_user: dict) -> dict:
        """Return the authenticated user's profile."""
        return {"user": current_user}
