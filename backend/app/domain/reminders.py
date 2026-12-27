"""Regras puras dos lembretes: horários, decisão do aviso e ofertas (F-25). Sem I/O."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from app.domain.languages import Language
from app.domain.time_zones import local_date

DEFAULT_REMINDER_TIME = time(19, 0)
REMINDER_TIME_MIN = time(6, 0)
REMINDER_TIME_MAX = time(21, 0)
STREAK_TIME = time(21, 30)
MERGE_FROM = time(20, 0)
TOLERANCE = timedelta(hours=1)

STREAK_MIN = 2
OFFERS_MAX = 2
SECOND_OFFER_STREAK = 3
SECOND_OFFER_DAYS = 3

_FIRST_WORD_OFFSETS = (2, 6)  # 3º e 7º dia, contando o do primeiro aviso como 1º
_DAILY_UNTIL = 2
_COMEBACK_DAYS = (3, 7)


class Slot(StrEnum):
    REMINDER = "reminder"
    STREAK = "streak"


class NoticeKind(StrEnum):
    FIRST_WORD = "first_word"
    DAILY = "daily"
    STREAK = "streak"
    COMEBACK = "comeback"


class ReminderStatus(StrEnum):
    NEVER = "never"
    OFF = "off"
    ON = "on"


class OfferKind(StrEnum):
    FIRST = "first"
    SECOND = "second"


@dataclass(frozen=True)
class ReminderSchedule:
    """Preferências de uma conta com lembretes ligados."""

    reminder_time: time
    activated_at: datetime
    schedule_updated_at: datetime
    time_zone: ZoneInfo
    time_zone_changed_at: datetime | None


@dataclass(frozen=True)
class SlotWindow:
    slot: Slot
    at: datetime


@dataclass(frozen=True)
class AccountState:
    today: date
    studied_today: bool
    streak: int  # ofensiva viva, contando até ontem
    last_study_day: date | None
    first_term_day: date | None  # termo mais antigo existente; None = sem termos
    activated_day: date
    first_word_day: date | None  # 1º aviso "primeira palavra" desde a ativação
    kinds_today: frozenset[NoticeKind]
    cards: int  # goal.remaining do idioma ativo
    can_practice: bool
    language: Language


@dataclass(frozen=True)
class Notice:
    kind: NoticeKind
    text_key: str
    target: str


def _at(day: date, moment: time, tz: ZoneInfo) -> datetime:
    # Em UTC: soma e comparação entre datas do mesmo fuso ignoram o horário de verão.
    return datetime.combine(day, moment, tzinfo=tz).astimezone(UTC)


def due_slots(prefs: ReminderSchedule, now: datetime) -> list[SlotWindow]:
    """Horários de hoje dentro da tolerância em `now`; o do lembrete vem antes."""
    tz = prefs.time_zone
    today = local_date(now, tz)
    reminder_at = _at(today, prefs.reminder_time, tz)
    streak_at = _at(today, STREAK_TIME, tz)
    changed_at = prefs.time_zone_changed_at

    # Ativar, mudar o horário ou trocar o fuso não dispara o que já passou.
    def armed(since: datetime, at: datetime) -> bool:
        return since <= at and (changed_at is None or changed_at <= at)

    due: list[SlotWindow] = []
    if armed(prefs.schedule_updated_at, reminder_at) and reminder_at <= now < min(
        reminder_at + TOLERANCE, streak_at
    ):
        due.append(SlotWindow(Slot.REMINDER, reminder_at))
    if armed(prefs.activated_at, streak_at) and streak_at <= now < streak_at + TOLERANCE:
        due.append(SlotWindow(Slot.STREAK, streak_at))
    return due


def validity(slot: Slot, kind: NoticeKind, today: date, tz: ZoneInfo) -> datetime:
    """Até quando um aviso não entregue ainda vale (RN-014)."""
    if kind is NoticeKind.STREAK:
        return _at(today + timedelta(days=1), time.min, tz)
    return _at(today, STREAK_TIME, tz)


def retry_deadline(slot_at: datetime, valid_until: datetime) -> datetime:
    return min(slot_at + TOLERANCE, valid_until)


def decide(slot: Slot, reminder_time: time, s: AccountState) -> Notice | None:
    if s.studied_today:
        return None
    in_danger = s.streak >= STREAK_MIN
    # Lembrete a partir das 20h ficaria colado no das 21h30: sai só o da ofensiva, no lugar dele.
    if slot is Slot.STREAK or (in_danger and reminder_time >= MERGE_FROM):
        if not in_danger or NoticeKind.STREAK in s.kinds_today:
            return None
        return _streak_notice(s)
    if s.first_term_day is None:
        return _first_word_notice(s)
    reference = max(s.last_study_day or s.first_term_day, s.activated_day)
    days_away = (s.today - reference).days
    if days_away <= _DAILY_UNTIL:
        return _daily_notice(s)
    if days_away in _COMEBACK_DAYS:
        return Notice(NoticeKind.COMEBACK, "comeback", "/")
    return None


def _first_word_notice(s: AccountState) -> Notice | None:
    if s.last_study_day is not None:
        return None
    if s.first_word_day is None or (s.today - s.first_word_day).days in _FIRST_WORD_OFFSETS:
        return Notice(NoticeKind.FIRST_WORD, "first_word", "/capture")
    return None


def _daily_notice(s: AccountState) -> Notice:
    if s.cards > 0:
        return Notice(NoticeKind.DAILY, "daily_cards", "/review")
    if s.can_practice:
        return Notice(NoticeKind.DAILY, "daily_practice", "/practice")
    return Notice(NoticeKind.DAILY, "daily_generic", "/")


def _streak_notice(s: AccountState) -> Notice:
    if s.cards > 0:
        return Notice(NoticeKind.STREAK, "streak", "/review")
    if s.can_practice:
        return Notice(NoticeKind.STREAK, "streak", "/practice")
    return Notice(NoticeKind.STREAK, "streak_idle", "/")


def reminder_status(*, enabled: bool, activated_at: datetime | None) -> ReminderStatus:
    if enabled:
        return ReminderStatus.ON
    return ReminderStatus.OFF if activated_at is not None else ReminderStatus.NEVER


def offer_for(
    status: ReminderStatus,
    offers_count: int,
    last_offer_at: datetime | None,
    streak: int,
    now: datetime,
    tz: ZoneInfo,
) -> OfferKind | None:
    if status is not ReminderStatus.NEVER:
        return None
    if offers_count == 0:
        return OfferKind.FIRST
    if (
        offers_count == 1
        and last_offer_at is not None
        and streak >= SECOND_OFFER_STREAK
        and (local_date(now, tz) - local_date(last_offer_at, tz)).days >= SECOND_OFFER_DAYS
    ):
        return OfferKind.SECOND
    return None
