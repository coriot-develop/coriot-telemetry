from pydantic import BaseModel, Field


class DeviceSettingRead(BaseModel):
    dev_eui: str
    device_name: str


class DeviceSettingUpdate(BaseModel):
    dev_eui: str = Field(..., min_length=16, max_length=16, pattern=r"^[0-9a-fA-F]{16}$")
    device_name: str = Field(..., min_length=1, max_length=255)

