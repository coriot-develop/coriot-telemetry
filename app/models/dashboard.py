from sqlalchemy import Column, DateTime, Integer, String, func

from app.db.auth import BaseAuth


DEFAULT_DEVICE_DEV_EUI = "421414b5397bffb1"
DEFAULT_DEVICE_NAME = "CORIOT_DS18_01"


class DashboardSetting(BaseAuth):
    __tablename__ = "dashboard_settings"

    id = Column(Integer, primary_key=True)
    dev_eui = Column(String(16), nullable=False)
    device_name = Column(String(255), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

