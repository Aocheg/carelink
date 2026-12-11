from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.connection import SessionLocal
from app.users.schemas import (
    PasswordChangeRequest,
    UserCreate,
    UserLogin,
    UserResponse,
    UserUpdate,
)
from app.users.service import (
    authenticate_user,
    change_user_password,
    create_user,
    get_users,
    update_user,
)
from app.users.dependencies import get_current_user, require_roles
from app.users.models import User
from app.users.tokens import create_access_token


router = APIRouter(
    prefix="/users",
    tags=["Users"]
)


def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()


@router.post(
    "/",
    response_model=UserResponse,
    status_code=201
)
def create_user_endpoint(
    user: UserCreate,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_roles("ADMIN")),
):
    try:
        return create_user(
            db,
            user.username,
            user.full_name,
            user.role,
            user.password,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail=str(e),
        )


@router.get(
    "/",
    response_model=list[UserResponse]
)
def get_users_endpoint(
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_roles("ADMIN")),
):
    return get_users(db)


@router.get(
    "/roles",
)
def get_roles_endpoint():
    from app.users.roles import ROLE_PERMISSIONS, SUPPORTED_ROLES
    return {
        "roles": sorted(SUPPORTED_ROLES),
        "permissions": {k: sorted(v) for k, v in ROLE_PERMISSIONS.items()},
    }



@router.get(
    "/me",
    response_model=UserResponse,
)
def get_me(
    current_user: User = Depends(get_current_user),
):
    return current_user


# ADD THE LOGIN ROUTE HERE

@router.post("/login")
def login(
    user: UserLogin,
    db: Session = Depends(get_db),
):
    authenticated_user = authenticate_user(
        db,
        user.username,
        user.password,
    )

    if authenticated_user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password",
        )

    access_token = create_access_token(
        user_id=authenticated_user.id,
        username=authenticated_user.username,
        role=authenticated_user.role,
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
    }


@router.patch(
    "/{user_id}",
    response_model=UserResponse,
)
def update_user_endpoint(
    user_id: int,
    user_update: UserUpdate,
    db: Session = Depends(get_db),
    admin_user: User = Depends(require_roles("ADMIN")),
):
    try:
        return update_user(
            db,
            user_id=user_id,
            update_data=user_update,
            actor_user_id=admin_user.id,
        )
    except ValueError as e:
        status_code = 404 if "not found" in str(e).lower() else 400
        raise HTTPException(status_code=status_code, detail=str(e))


@router.post("/me/password")
def change_my_password_endpoint(
    payload: PasswordChangeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        change_user_password(
            db,
            user_id=current_user.id,
            current_password=payload.current_password,
            new_password=payload.new_password,
        )
        return {"status": "PASSWORD_UPDATED"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))