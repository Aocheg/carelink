from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit.service import create_audit_log
from app.users.models import User
from app.users.roles import validate_role
from app.users.security import hash_password, verify_password

def create_user(
    db: Session,
    username: str,
    full_name: str,
    role: str,
    password: str,
):
    normalized_role = validate_role(role)
    password_hash = hash_password(password)

    user = User(
        username=username,
        password_hash=password_hash,
        full_name=full_name,
        role=normalized_role,
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    except IntegrityError:
        db.rollback()
        raise ValueError(f"User with username '{username}' already exists")


def get_users(db: Session):
    result = db.execute(
        select(User).order_by(User.id)
    )

    return result.scalars().all()


def get_user_by_id(db: Session, user_id: int):
    result = db.execute(
        select(User).where(User.id == user_id)
    )

    return result.scalar_one_or_none()
def authenticate_user(
    db: Session,
    username: str,
    password: str,
):
    result = db.execute(
        select(User).where(User.username == username)
    )

    user = result.scalar_one_or_none()

    if user is None:
        return None

    if not verify_password(password, user.password_hash):
        return None

    if not user.is_active:
        return None

    return user


def update_user(
    db: Session,
    user_id: int,
    update_data,
    actor_user_id: int | None = None,
):
    user = db.get(User, user_id)
    if user is None:
        raise ValueError("User not found")

    changes = update_data.model_dump(exclude_unset=True)
    if not changes:
        raise ValueError("No fields provided for user update")

    if "is_active" in changes and changes["is_active"] is False and actor_user_id == user.id:
        raise ValueError("Administrators cannot deactivate their own active account")

    if "full_name" in changes:
        cleaned = (changes["full_name"] or "").strip()
        if not cleaned:
            raise ValueError("full_name cannot be empty")
        changes["full_name"] = cleaned

    if "role" in changes and changes["role"] is not None:
        changes["role"] = validate_role(changes["role"])

    for field, value in changes.items():
        setattr(user, field, value)
    user.updated_at = datetime.now(timezone.utc)

    try:
        db.flush()
        create_audit_log(
            db,
            user_id=actor_user_id,
            action="UPDATE",
            entity_type="USER",
            entity_id=user.id,
            details=f"User {user.username} updated ({', '.join(sorted(changes.keys()))})",
        )
        db.commit()
        db.refresh(user)
        return user
    except Exception:
        db.rollback()
        raise


def change_user_password(
    db: Session,
    user_id: int,
    current_password: str,
    new_password: str,
):
    user = db.get(User, user_id)
    if user is None:
        raise ValueError("User not found")

    if not verify_password(current_password, user.password_hash):
        raise ValueError("Current password is incorrect")

    if len(new_password.strip()) < 8:
        raise ValueError("New password must be at least 8 characters")

    user.password_hash = hash_password(new_password)
    user.updated_at = datetime.now(timezone.utc)

    try:
        db.flush()
        create_audit_log(
            db,
            user_id=user.id,
            action="PASSWORD_CHANGE",
            entity_type="USER",
            entity_id=user.id,
            details=f"Password updated for user {user.username}",
        )
        db.commit()
        db.refresh(user)
        return user
    except Exception:
        db.rollback()
        raise