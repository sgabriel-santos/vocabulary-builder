"""Fuso horário da conta (F-26, ADR 0022)."""

from datetime import UTC, date, datetime, time
from enum import StrEnum
from functools import cache
from zoneinfo import ZoneInfo, available_timezones

from app.domain.enrichment import BUSINESS_TZ

DEFAULT_TIME_ZONE = BUSINESS_TZ
TIME_ZONE_MAX = 64


class DeviceKind(StrEnum):
    PHONE = "phone"
    COMPUTER = "computer"


@cache
def _known() -> frozenset[str]:
    # `localtime` depende da máquina; `Factory` não é uma região.
    return frozenset(available_timezones() - {"localtime", "Factory"})


def is_known_time_zone(name: str) -> bool:
    # Só compara: passar texto recebido a `ZoneInfo` o trataria como caminho de arquivo.
    return name in _known()


def resolve_time_zone(name: str | None) -> ZoneInfo:
    # Região que o tzdata deixou de ter não pode derrubar a conta.
    if name is not None and is_known_time_zone(name):
        return ZoneInfo(name)
    return DEFAULT_TIME_ZONE


def accepts_report(current: str | None, reported: str, device: DeviceKind) -> bool:
    """O aparelho informado troca o fuso gravado da conta? (RN-002)"""
    if not is_known_time_zone(reported) or reported == current:
        return False
    return current is None or device is DeviceKind.PHONE


def local_date(moment: datetime, tz: ZoneInfo) -> date:
    if moment.tzinfo is None:
        raise ValueError("moment must be timezone-aware")
    return moment.astimezone(tz).date()


def local_day_start(day: date, tz: ZoneInfo) -> datetime:
    """Primeiro instante do dia em `tz`, em UTC."""
    return datetime.combine(day, time.min, tzinfo=tz).astimezone(UTC)
