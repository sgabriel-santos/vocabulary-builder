from pydantic import BaseModel, Field

from app.domain.time_zones import TIME_ZONE_MAX, DeviceKind


class TimeZoneRequest(BaseModel):
    # Região desconhecida não é 422: o serviço responde sem mudar nada.
    time_zone: str = Field(min_length=1, max_length=TIME_ZONE_MAX)
    device: DeviceKind


class TimeZoneResponse(BaseModel):
    time_zone: str
    changed: bool
