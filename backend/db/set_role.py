"""Set a user's role from the command line (for bootstrapping the first admin).

Usage (run from the ``backend/`` folder):

    python db/set_role.py --list
    python db/set_role.py you@example.com admin

Registration in the app always creates an ``end_user``. Register your account
in the UI first, then run this script once to promote it to ``admin`` (or
``agent``). Requires the backend ``.env`` to be configured.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import text

sys.path.append(str(Path(__file__).resolve().parent.parent))

from db.database import SessionLocal  # noqa: E402

VALID_ROLES = ("end_user", "agent", "admin")


def list_users(db) -> int:
    rows = db.execute(
        text(
            "SELECT full_name, email, role::text, is_active "
            "FROM users ORDER BY created_at"
        )
    ).all()
    if not rows:
        print("No users found. Register an account in the app first.")
        return 1
    for full_name, email, role, is_active in rows:
        status = "active" if is_active else "inactive"
        print(f"{email}  |  {role}  |  {status}  |  {full_name}")
    return 0


def set_role(db, email: str, role: str) -> int:
    row = db.execute(
        text(
            "SELECT id, role::text FROM users "
            "WHERE LOWER(email) = LOWER(:email)"
        ),
        {"email": email.strip()},
    ).first()
    if row is None:
        print(f"No user found with email {email!r}.")
        return 1
    user_id, current_role = row
    if current_role == role:
        print(f"{email} is already {role}.")
        return 0
    db.execute(
        text(
            "UPDATE users SET role = CAST(:role AS user_role), updated_at = NOW() "
            "WHERE id = CAST(:id AS uuid)"
        ),
        {"role": role, "id": str(user_id)},
    )
    db.commit()
    print(f"Updated {email}: {current_role} -> {role}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Set a Hush Ticketing user's role."
    )
    parser.add_argument("email", nargs="?", help="Email of the user to update")
    parser.add_argument("role", nargs="?", choices=VALID_ROLES, help="New role")
    parser.add_argument(
        "--list", action="store_true", help="List users and their roles"
    )
    args = parser.parse_args(argv)

    if not args.list and (not args.email or not args.role):
        parser.print_help()
        return 2

    db = SessionLocal()
    try:
        if args.list:
            return list_users(db)
        return set_role(db, args.email, args.role)
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
