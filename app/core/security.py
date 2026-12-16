"""Role-based access control (RBAC) and branch isolation enforcement."""

from enum import Enum
from typing import Iterable

from app.core.exceptions import AuthorizationError


class UserRole(str, Enum):
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    PRINCIPAL = "principal"
    TEACHER = "teacher"
    STUDENT = "student"
    PARENT = "parent"


MANAGER_ROLES = {UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.PRINCIPAL}

ROLE_PERMISSIONS: dict[UserRole, set[str]] = {
    UserRole.SUPER_ADMIN: {
        "schools:manage",
        "branches:manage",
        "users:manage",
        "academics:manage",
        "timetable:generate",
        "timetable:edit",
        "timetable:review",
        "timetable:publish",
        "timetable:view_all",
        "audit:view",
        "exports:download",
    },
    UserRole.ADMIN: {
        "branches:manage",
        "users:manage",
        "academics:manage",
        "timetable:generate",
        "timetable:edit",
        "timetable:review",
        "timetable:publish",
        "timetable:view_all",
        "audit:view",
        "exports:download",
    },
    UserRole.PRINCIPAL: {
        "users:manage",
        "academics:manage",
        "timetable:generate",
        "timetable:edit",
        "timetable:review",
        "timetable:publish",
        "timetable:view_all",
        "audit:view",
        "exports:download",
    },
    UserRole.TEACHER: {
        "availability:self_manage",
        "timetable:view_published",
        "exports:download",
    },
    UserRole.STUDENT: {
        "timetable:view_published",
        "exports:download",
    },
    UserRole.PARENT: {
        "timetable:view_published",
        "exports:download",
    },
}


def has_permission(role: UserRole | str, permission: str) -> bool:
    role_enum = UserRole(role) if not isinstance(role, UserRole) else role
    return permission in ROLE_PERMISSIONS.get(role_enum, set())


def require_roles(role: UserRole | str, allowed_roles: Iterable[UserRole]) -> None:
    role_enum = UserRole(role) if not isinstance(role, UserRole) else role
    if role_enum not in set(allowed_roles):
        raise AuthorizationError(
            f"Role '{role_enum.value}' is not authorized to perform this action."
        )


def assert_branch_scope(
    user_role: UserRole | str,
    user_school_id: str | None,
    user_branch_id: str | None,
    target_school_id: str | None = None,
    target_branch_id: str | None = None,
) -> None:
    """Enforce multi-school and multi-branch data isolation at the application layer."""
    role_enum = UserRole(user_role) if not isinstance(user_role, UserRole) else user_role
    if role_enum == UserRole.SUPER_ADMIN:
        return
    if role_enum == UserRole.ADMIN:
        if target_school_id and user_school_id != target_school_id:
            raise AuthorizationError("Cross-school access is prohibited.")
        return
    if target_branch_id and user_branch_id != target_branch_id:
        raise AuthorizationError("Cross-branch access is prohibited.")
