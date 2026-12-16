"""Generic Supabase repository with branch isolation and error handling."""

from typing import Any, Generic, TypeVar
from pydantic import BaseModel
from supabase import Client

from app.core.exceptions import DatabaseError, NotFoundError, ValidationError

T = TypeVar("T", bound=BaseModel)


class BaseRepository(Generic[T]):
    """Reusable CRUD repository backed by a Supabase table."""

    def __init__(self, client: Client, table_name: str, model_cls: type[T] | None = None):
        self.client = client
        self.table_name = table_name
        self.model_cls = model_cls

    def _serialize(self, payload: BaseModel | dict[str, Any]) -> dict[str, Any]:
        if isinstance(payload, BaseModel):
            return payload.model_dump(mode="json", exclude_none=True)
        return dict(payload)

    def list(
        self,
        *,
        filters: dict[str, Any] | None = None,
        order_by: str | None = None,
        ascending: bool = True,
        limit: int = 1000,
    ) -> list[dict[str, Any]]:
        try:
            query = self.client.table(self.table_name).select("*")
            if filters:
                for key, val in filters.items():
                    if val is not None:
                        query = query.eq(key, val)
            if order_by:
                query = query.order(order_by, desc=not ascending)
            if limit and limit > 1000:
                all_rows: list[dict[str, Any]] = []
                offset = 0
                page_size = 1000
                while offset < limit:
                    end = min(offset + page_size - 1, limit - 1)
                    resp = query.range(offset, end).execute()
                    batch = resp.data or []
                    all_rows.extend(batch)
                    if len(batch) < page_size:
                        break
                    offset += page_size
                return all_rows
            if limit:
                query = query.limit(limit)
            resp = query.execute()
            return resp.data or []
        except Exception as exc:
            raise DatabaseError(f"Failed to list {self.table_name}: {exc}") from exc

    def get_by_id(self, record_id: str) -> dict[str, Any]:
        try:
            resp = (
                self.client.table(self.table_name)
                .select("*")
                .eq("id", record_id)
                .limit(1)
                .execute()
            )
            if not resp.data:
                raise NotFoundError(f"{self.table_name} record '{record_id}' not found.")
            return resp.data[0]
        except NotFoundError:
            raise
        except Exception as exc:
            raise DatabaseError(f"Failed to fetch {self.table_name} '{record_id}': {exc}") from exc

    def create(self, payload: BaseModel | dict[str, Any]) -> dict[str, Any]:
        if self.model_cls and isinstance(payload, dict):
            payload = self.model_cls(**payload)
        data = self._serialize(payload)
        try:
            resp = self.client.table(self.table_name).insert(data).execute()
            if not resp.data:
                raise DatabaseError(f"Insert into {self.table_name} returned no data.")
            return resp.data[0]
        except Exception as exc:
            msg = str(exc)
            if "duplicate key" in msg.lower() or "23505" in msg:
                raise ValidationError(f"Duplicate record in {self.table_name}: {msg}") from exc
            if "foreign key" in msg.lower() or "23503" in msg:
                raise ValidationError(f"Invalid reference in {self.table_name}: {msg}") from exc
            raise DatabaseError(f"Failed to create {self.table_name}: {exc}") from exc

    def update(self, record_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        if not updates:
            return self.get_by_id(record_id)
        try:
            resp = (
                self.client.table(self.table_name)
                .update(updates)
                .eq("id", record_id)
                .execute()
            )
            if not resp.data:
                raise NotFoundError(f"{self.table_name} record '{record_id}' not found.")
            return resp.data[0]
        except NotFoundError:
            raise
        except Exception as exc:
            msg = str(exc)
            if "duplicate key" in msg.lower() or "23505" in msg:
                raise ValidationError(f"Duplicate or conflicting record in {self.table_name}: {msg}") from exc
            if "foreign key" in msg.lower() or "23503" in msg:
                raise ValidationError(f"Invalid reference in {self.table_name}: {msg}") from exc
            raise DatabaseError(f"Failed to update {self.table_name} '{record_id}': {exc}") from exc

    def delete(self, record_id: str) -> bool:
        try:
            resp = (
                self.client.table(self.table_name)
                .delete()
                .eq("id", record_id)
                .execute()
            )
            if not resp.data:
                raise NotFoundError(f"{self.table_name} record '{record_id}' not found.")
            return True
        except NotFoundError:
            raise
        except Exception as exc:
            raise DatabaseError(f"Failed to delete {self.table_name} '{record_id}': {exc}") from exc
