"""Authentication, session management, and RBAC user provisioning via Supabase Auth."""

from dataclasses import dataclass
from typing import Any

from app.core.exceptions import AuthenticationError, AuthorizationError, DatabaseError
from app.core.security import UserRole, require_roles
from app.db.supabase_client import get_admin_client, get_anon_client


@dataclass
class AuthSession:
    user_id: str
    email: str
    access_token: str
    refresh_token: str
    role: UserRole
    full_name: str
    school_id: str | None
    branch_id: str | None


class AuthService:
    """Handles login, logout, password reset, and user profile resolution."""

    def login(self, email: str, password: str) -> AuthSession:
        if not email or not password:
            raise AuthenticationError("Email and password are required.")
        client = get_anon_client()
        try:
            res = client.auth.sign_in_with_password({"email": email.strip(), "password": password})
        except Exception as exc:
            raise AuthenticationError(f"Invalid credentials or login failed: {exc}") from exc

        if not res.user or not res.session:
            raise AuthenticationError("Authentication failed: no active session returned.")

        profile = self._fetch_profile(res.user.id, res.session.access_token)
        if not profile.get("is_active", True):
            raise AuthorizationError("Your account has been deactivated. Contact an administrator.")

        return AuthSession(
            user_id=res.user.id,
            email=res.user.email or email,
            access_token=res.session.access_token,
            refresh_token=res.session.refresh_token,
            role=UserRole(profile["role"]),
            full_name=profile["full_name"],
            school_id=profile.get("school_id"),
            branch_id=profile.get("branch_id"),
        )

    def logout(self, access_token: str | None = None) -> None:
        client = get_anon_client(access_token)
        try:
            client.auth.sign_out()
        except Exception:
            # Session may already be expired; treat sign-out idempotently
            pass

    def send_password_reset(self, email: str, redirect_to: str | None = None) -> None:
        if not email:
            raise AuthenticationError("Email is required for password reset.")
        client = get_anon_client()
        try:
            options = {"redirect_to": redirect_to} if redirect_to else {}
            client.auth.reset_password_for_email(email.strip(), options=options)
        except Exception as exc:
            raise AuthenticationError(f"Could not send password reset email: {exc}") from exc

    def create_user_with_role(
        self,
        *,
        actor_role: UserRole,
        email: str,
        password: str,
        full_name: str,
        role: UserRole,
        school_id: str | None,
        branch_id: str | None,
        phone: str | None = None,
    ) -> dict[str, Any]:
        """Provision a new Supabase Auth user and matching user_profiles row."""
        require_roles(actor_role, {UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.PRINCIPAL})
        if role == UserRole.SUPER_ADMIN and actor_role != UserRole.SUPER_ADMIN:
            raise AuthorizationError("Only Super Admins can create Super Admin accounts.")
        if role == UserRole.ADMIN and actor_role not in {UserRole.SUPER_ADMIN, UserRole.ADMIN}:
            raise AuthorizationError("Only Super Admins or School Admins can create Admin accounts.")

        admin = get_admin_client()
        user_id: str | None = None
        try:
            created = admin.auth.admin.create_user(
                {
                    "email": email.strip(),
                    "password": password,
                    "email_confirm": True,
                    "user_metadata": {"full_name": full_name, "role": role.value},
                }
            )
            user_id = created.user.id
            profile_payload = {
                "id": user_id,
                "email": email.strip(),
                "full_name": full_name,
                "role": role.value,
                "school_id": school_id,
                "branch_id": branch_id,
                "phone": phone,
                "is_active": True,
            }
            resp = admin.table("user_profiles").insert(profile_payload).execute()
            return (resp.data or [profile_payload])[0]
        except Exception as exc:
            if user_id:
                try:
                    admin.auth.admin.delete_user(user_id)
                except Exception:
                    pass
            raise DatabaseError(f"Failed to provision user '{email}': {exc}") from exc

    def _fetch_profile(self, user_id: str, access_token: str) -> dict[str, Any]:
        client = get_anon_client(access_token)
        try:
            resp = (
                client.table("user_profiles")
                .select("*")
                .eq("id", user_id)
                .limit(1)
                .execute()
            )
            if resp.data:
                return resp.data[0]
        except Exception:
            pass

        # Fallback to admin client in case RLS hasn't been applied yet
        try:
            admin = get_admin_client()
            resp = (
                admin.table("user_profiles")
                .select("*")
                .eq("id", user_id)
                .limit(1)
                .execute()
            )
            if resp.data:
                return resp.data[0]
        except Exception as exc:
            raise AuthenticationError(f"Unable to load user profile: {exc}") from exc

        raise AuthenticationError(
            "User profile not found in 'user_profiles'. Ensure an admin has provisioned your role."
        )
