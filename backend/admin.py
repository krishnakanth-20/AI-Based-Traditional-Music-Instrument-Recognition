from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, StrictBool
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from backend.auth import DatabaseSession, require_roles, revoke_user_sessions
from backend.auth_schemas import UserResponse
from backend.models import AccountToken, AdminAuditEvent, Role, User

router = APIRouter(prefix="/api/admin", tags=["administration"])
AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]
contributor_router = APIRouter(prefix="/api/access", tags=["authorization"])
ContributorUser = Annotated[User, Depends(require_roles(Role.ADMIN, Role.CONTRIBUTOR))]


class RoleChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Role


class StatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: StrictBool


def lock_admin_changes(db: Session) -> None:
    if db.get_bind().dialect.name == "postgresql":
        # Serialize changes to the active-admin set, including CLI bootstrap.
        db.execute(text("SELECT pg_advisory_xact_lock(73006107)"))


def lock_target(db: Session, actor: User, user_id: UUID) -> User:
    lock_admin_changes(db)
    db.refresh(actor)
    if not actor.is_active or actor.role != Role.ADMIN:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    target = db.get(User, user_id, with_for_update=True, populate_existing=True)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    return target


def protect_last_admin(db: Session, target: User) -> None:
    if target.role == Role.ADMIN and target.is_active:
        active_admins = db.scalar(select(func.count()).select_from(User).where(
            User.role == Role.ADMIN, User.is_active.is_(True)
        ))
        if active_admins <= 1:
            raise HTTPException(status_code=409, detail="At least one active admin is required")


@router.get("/users", response_model=list[UserResponse])
def list_users(
    _actor: AdminUser,
    db: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[User]:
    return list(db.scalars(select(User).order_by(User.created_at, User.id).offset(offset).limit(limit)))


@router.patch("/users/{user_id}/role", response_model=UserResponse)
def change_role(user_id: UUID, body: RoleChange, actor: AdminUser, db: DatabaseSession) -> User:
    target = lock_target(db, actor, user_id)
    if target.role != body.role:
        if body.role != Role.ADMIN:
            protect_last_admin(db, target)
        db.add(AdminAuditEvent(actor_id=actor.id, target_id=target.id, action="user.role_changed",
                               details={"previous": target.role, "current": body.role}))
        target.role = body.role
        revoke_user_sessions(db, target)
    db.commit()
    return target


@router.patch("/users/{user_id}/status", response_model=UserResponse)
def change_status(user_id: UUID, body: StatusChange, actor: AdminUser, db: DatabaseSession) -> User:
    target = lock_target(db, actor, user_id)
    if target.is_active and not body.is_active:
        protect_last_admin(db, target)
        revoke_user_sessions(db, target)
        db.execute(delete(AccountToken).where(AccountToken.user_id == target.id))
    if target.is_active != body.is_active:
        db.add(AdminAuditEvent(actor_id=actor.id, target_id=target.id, action="user.status_changed",
                               details={"previous": target.is_active, "current": body.is_active}))
        target.is_active = body.is_active
    db.commit()
    return target


@contributor_router.get("/contributor")
def contributor_access(user: ContributorUser) -> dict[str, str]:
    return {"role": user.role}
