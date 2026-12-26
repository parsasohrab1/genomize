"""FastAPI dependencies: authentication, RBAC and multi-tenant."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from barekat_genomics.core.config import get_settings
from barekat_genomics.core.database import get_db
from barekat_genomics.core.rbac import (
    Permission,
    has_permission,
    is_physician_role,
    is_privileged_role,
)
from barekat_genomics.core.security import TokenDecodeError, verify_access_token
from barekat_genomics.core.tenant import set_current_org_id
from barekat_genomics.models.patient import Patient
from barekat_genomics.models.organization import OrganizationMembership
from barekat_genomics.models.user import User
from barekat_genomics.services.organization_service import OrganizationService

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


@dataclass
class CurrentUser:
    id: uuid.UUID
    email: str
    role: str
    full_name: str
    organization_id: uuid.UUID | None = None


_DEV_USER = CurrentUser(
    id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
    email="dev@barekat.local",
    role="admin",
    full_name="Dev Admin",
    organization_id=None,
)


async def get_current_user(
    token: Annotated[str | None, Depends(oauth2_scheme)],
    db: Session = Depends(get_db),
    x_organization_id: Annotated[str | None, Header(alias="X-Organization-Id")] = None,
) -> CurrentUser:
    settings = get_settings()
    if not settings.auth_enabled:
        if settings.app_env != "development":
            raise HTTPException(status_code=503, detail="Authentication configuration required")
        org = OrganizationService(db).ensure_default()
        set_current_org_id(org.id)
        return CurrentUser(
            id=_DEV_USER.id,
            email=_DEV_USER.email,
            role=_DEV_USER.role,
            full_name=_DEV_USER.full_name,
            organization_id=org.id,
        )

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = verify_access_token(token)
        user_id = uuid.UUID(payload["sub"])
    except (TokenDecodeError, KeyError, ValueError, TypeError, AttributeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user or payload.get("role") != user.role:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session no longer valid")

    try:
        org_id = uuid.UUID(payload["org"]) if "org" in payload else user.organization_id
    except (ValueError, TypeError, AttributeError) as exc:
        raise HTTPException(status_code=401, detail="Invalid token organization") from exc
    if x_organization_id is not None:
        try:
            org_id = uuid.UUID(x_organization_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid X-Organization-Id") from exc

    org = OrganizationService(db).get(org_id) if org_id else None
    if not org or not org.is_active:
        raise HTTPException(status_code=403, detail="Active organization required")
    if org_id != user.organization_id:
        membership = db.query(OrganizationMembership).filter_by(
            user_id=user.id, organization_id=org_id
        ).first()
        if not membership or (user.role == "admin" and membership.org_role not in ("admin", "owner")):
            raise HTTPException(status_code=403, detail="Organization access denied")

    set_current_org_id(org_id)
    return CurrentUser(
        id=user.id,
        email=user.email,
        role=user.role,
        full_name=user.full_name,
        organization_id=org_id,
    )


def require_permission(permission: Permission):
    async def checker(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not has_permission(user.role, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access not allowed: {permission.value}",
            )
        return user

    return checker


def can_access_patient(user: CurrentUser, patient: Patient) -> bool:
    if not patient or user.organization_id is None or patient.organization_id != user.organization_id:
        return False
    if is_privileged_role(user.role):
        return True
    if is_physician_role(user.role):
        return patient.assigned_clinician_id == user.id
    return False


def assert_patient_access(user: CurrentUser, patient: Patient) -> None:
    if not can_access_patient(user, patient):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access to this patient is not allowed")
