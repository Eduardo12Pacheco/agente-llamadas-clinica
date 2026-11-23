"""Runtime setting overrides stored in ``app_settings`` (T5)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from clinic_voice_agent.adapters.persistence.models import AppSetting
from clinic_voice_agent.domain.models import SettingRecord
from clinic_voice_agent.domain.policy.redaction import redact


class SqliteSettingsStore:
    """Small JSON key/value store with an audit-friendly actor column."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def get(self, key: str) -> Any:
        record = self.record(key)
        return None if record is None else record.value

    def set(self, key: str, value: Any, *, updated_by: str, updated_at: datetime) -> None:
        statement = sqlite_insert(AppSetting).values(
            key=key,
            value=value,
            updated_by=updated_by,
            updated_at=updated_at,
        )
        statement = statement.on_conflict_do_update(
            index_elements=[AppSetting.key],
            set_={
                "value": value,
                "updated_by": updated_by,
                "updated_at": updated_at,
            },
        )
        with self._engine.begin() as connection:
            connection.execute(statement)

    def all(self) -> dict[str, Any]:
        with self._engine.connect() as connection:
            rows = connection.execute(AppSetting.__table__.select().order_by(AppSetting.key)).all()
        return {row.key: row.value for row in rows}

    def record(self, key: str) -> SettingRecord | None:
        with self._engine.connect() as connection:
            row = connection.execute(
                AppSetting.__table__.select().where(AppSetting.key == key)
            ).first()
        if row is None:
            return None
        return SettingRecord(
            key=row.key,
            value=row.value,
            updated_by=redact(row.updated_by),
            updated_at=row.updated_at,
        )
