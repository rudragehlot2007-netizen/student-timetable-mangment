"""Notification service for branch-scoped and role-targeted alerts."""

from typing import Any
from supabase import Client

from app.models.domain import NotificationCreate
from app.repositories.entities import NotificationRepository


class NotificationService:
    def __init__(self, client: Client):
        self.repo = NotificationRepository(client)

    def send_notification(
        self,
        *,
        school_id: str,
        branch_id: str | None,
        title: str,
        message: str,
        category: str = "system",
        recipient_role: str | None = None,
        recipient_user_id: str | None = None,
        created_by: str | None = None,
    ) -> dict[str, Any]:
        payload = NotificationCreate(
            school_id=school_id,
            branch_id=branch_id,
            title=title,
            message=message,
            category=category,
            recipient_role=recipient_role,
            recipient_user_id=recipient_user_id,
            created_by=created_by,
        )
        return self.repo.create(payload)

    def list_for_user(
        self,
        *,
        branch_id: str | None,
        user_id: str,
        role: str,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        fetch_limit = max(limit * 5, 200)
        rows = self.repo.list(
            order_by="created_at",
            ascending=False,
            limit=fetch_limit,
        )
        filtered = [
            r
            for r in rows
            if (branch_id is None or r.get("branch_id") in (branch_id, None))
            and (
                r.get("recipient_user_id") == user_id
                or (
                    r.get("recipient_user_id") is None
                    and (r.get("recipient_role") is None or r.get("recipient_role") == role)
                )
            )
        ]
        return filtered[:limit]

    def mark_as_read(self, notification_id: str) -> dict[str, Any] | None:
        try:
            return self.repo.update(notification_id, {"is_read": True})
        except Exception:
            return None
