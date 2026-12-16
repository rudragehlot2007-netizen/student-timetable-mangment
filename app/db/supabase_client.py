"""Supabase client factory supporting user-scoped RLS and admin service-role access."""

from supabase import Client, create_client

from app.config import get_settings
from app.core.exceptions import DatabaseError


def get_anon_client(access_token: str | None = None) -> Client:
    """Create a Supabase client using the anon key and optional user JWT for RLS."""
    settings = get_settings()
    client = create_client(settings.supabase_url, settings.supabase_anon_key)
    if access_token:
        client.postgrest.auth(access_token)
    return client


def get_admin_client() -> Client:
    """Create a server-side Supabase client using the service_role key."""
    settings = get_settings()
    if not settings.supabase_service_role_key:
        raise DatabaseError(
            "SUPABASE_SERVICE_ROLE_KEY is not configured in the environment."
        )
    return create_client(settings.supabase_url, settings.supabase_service_role_key)
