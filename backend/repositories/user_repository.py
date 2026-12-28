from uuid import UUID
from sqlalchemy import text
from sqlalchemy.orm import Session


class UserRepository:
    @staticmethod
    def find_by_email(db: Session, email: str) -> dict | None:
        row = (
            db.execute(
                text(
                    """
                    SELECT id, full_name, email, password_hash,
                           role::text AS role, department, is_active
                    FROM users
                    WHERE LOWER(email) = LOWER(CAST(:email AS text))
                    LIMIT 1;
                    """
                ),
                {"email": email},
            )
            .mappings()
            .first()
        )
        return dict(row) if row else None

    @staticmethod
    def find_by_id(db: Session, user_id: str | UUID) -> dict | None:
        row = (
            db.execute(
                text(
                    """
                    SELECT id, full_name, email, role::text AS role,
                           department, is_active, created_at
                    FROM users
                    WHERE id = CAST(:user_id AS uuid)
                    LIMIT 1;
                    """
                ),
                {"user_id": str(user_id)},
            )
            .mappings()
            .first()
        )
        return dict(row) if row else None

    @staticmethod
    def create_user(
        db: Session,
        full_name: str,
        email: str,
        password_hash: str,
        department: str | None = None,
        role: str = "end_user",
    ) -> dict:
        row = (
            db.execute(
                text(
                    """
                    INSERT INTO users (full_name, email, password_hash, role, department)
                    VALUES (
                        :full_name, :email, :password_hash,
                        CAST(:role AS user_role), :department
                    )
                    RETURNING id, full_name, email, role::text AS role,
                              department, is_active, created_at;
                    """
                ),
                {
                    "full_name": full_name,
                    "email": email.lower(),
                    "password_hash": password_hash,
                    "role": role,
                    "department": department,
                },
            )
            .mappings()
            .first()
        )
        db.commit()
        return dict(row)
