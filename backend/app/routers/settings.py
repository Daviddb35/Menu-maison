from __future__ import annotations

from fastapi import APIRouter

from ..database import get_connection, load_settings, save_settings
from ..models import SettingsModel

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("", response_model=SettingsModel)
def get_settings() -> SettingsModel:
    with get_connection() as conn:
        return load_settings(conn)


@router.put("", response_model=SettingsModel)
def update_settings(payload: SettingsModel) -> SettingsModel:
    with get_connection() as conn:
        return save_settings(conn, payload)
