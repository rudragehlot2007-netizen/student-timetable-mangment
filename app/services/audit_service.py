"""Audit logging service for tracking CRUD, timetable edits, and workflow transitions."""

from typing import Any
from supabase import Client

from app.repositories.entities import AuditLogRepository


class AuditService:
    def __init__(self, client: Client):
        self.repo = AuditLogRepository(client)

    def log(
        self,
        *,
        action: str,
        entity_type: str,
        entity_id: str | None = None,
        school_id: str | None = None,
        branch_id: str | None = None,
        user_id: str | None = None,
        user_email: str | None = None,
        user_role: str | None = None,
        old_data: dict[str, Any] | None = None,
        new_data: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        payload = {
            "school_id": school_id,
            "branch_id": branch_id,
            "user_id": user_id,
            "user_email": user_email,
            "user_role": user_role,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "old_data": old_data,
            "new_data": new_data,
            "metadata": metadata or {},
        }
        try:
            return self.repo.create(payload)
        except Exception:
            # Audit failure should never silently corrupt user data, but should not crash non-critical reads
            return None
