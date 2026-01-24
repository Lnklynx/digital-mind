from __future__ import annotations

from datetime import datetime


def format_datetime_iso(dt: datetime | None) -> str | None:
    """格式化 datetime 为 ISO 8601 字符串"""
    if dt is None:
        return None
    return dt.isoformat()
