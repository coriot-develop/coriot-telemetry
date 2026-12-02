from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependencies import require_roles
from app.db.auth import get_db_auth
from app.models.dashboard import (
    DEFAULT_DEVICE_DEV_EUI,
    DEFAULT_DEVICE_NAME,
    DashboardSetting,
)
from app.schemas.dashboard import DeviceSettingRead, DeviceSettingUpdate


router = APIRouter(prefix="/settings", tags=["settings"])


def _get_or_create_device_setting(db: Session) -> DashboardSetting:
    setting = db.get(DashboardSetting, 1)
    if setting is None:
        setting = DashboardSetting(
            id=1,
            dev_eui=DEFAULT_DEVICE_DEV_EUI,
            device_name=DEFAULT_DEVICE_NAME,
        )
        db.add(setting)
        db.commit()
        db.refresh(setting)
    return setting


@router.get("/device", response_model=DeviceSettingRead)
def get_device_setting(db: Session = Depends(get_db_auth)):
    setting = _get_or_create_device_setting(db)
    return setting


@router.put("/device", response_model=DeviceSettingRead)
def update_device_setting(
    payload: DeviceSettingUpdate,
    db: Session = Depends(get_db_auth),
    _current_user=Depends(require_roles("admin")),
):
    setting = _get_or_create_device_setting(db)
    setting.dev_eui = payload.dev_eui.lower()
    setting.device_name = payload.device_name
    db.commit()
    db.refresh(setting)
    return setting

