from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest

from app.domain.enrichment import BUSINESS_TZ
from app.domain.languages import Language
from app.domain.reminders import (
    AccountState,
    Notice,
    NoticeKind,
    OfferKind,
    ReminderSchedule,
    ReminderStatus,
    Slot,
    SlotWindow,
    decide,
    due_slots,
    offer_for,
    reminder_status,
    retry_deadline,
    validity,
)

TODAY = date(2026, 12, 23)
SECOND = timedelta(seconds=1)
EVENING = time(19)


def at(hour: int, minute: int = 0, second: int = 0, *, day: date = TODAY) -> datetime:
    return datetime.combine(day, time(hour, minute, second), tzinfo=BUSINESS_TZ)


def ago(days: int) -> date:
    return TODAY - timedelta(days=days)


def schedule(
    reminder_time: time = EVENING,
    *,
    activated_at: datetime | None = None,
    schedule_updated_at: datetime | None = None,
) -> ReminderSchedule:
    before = at(8, day=ago(10))
    return ReminderSchedule(reminder_time, activated_at or before, schedule_updated_at or before)


def state(**overrides: Any) -> AccountState:
    base = AccountState(
        today=TODAY,
        studied_today=False,
        streak=0,
        last_study_day=None,
        first_term_day=ago(0),
        activated_day=ago(30),
        first_word_day=None,
        kinds_today=frozenset(),
        cards=5,
        can_practice=True,
        language=Language.EN,
    )
    return replace(base, **overrides)


def no_terms(**overrides: Any) -> AccountState:
    return state(first_term_day=None, cards=0, can_practice=False, **overrides)


def slots(prefs: ReminderSchedule, now: datetime) -> list[Slot]:
    return [window.slot for window in due_slots(prefs, now)]


# --- Horários ---


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (at(18, 59, 59), []),
        (at(19), [Slot.REMINDER]),
        (at(19, 59, 59), [Slot.REMINDER]),
        (at(20), []),
        (at(21, 29, 59), []),
        (at(21, 30), [Slot.STREAK]),
        (at(22, 29, 59), [Slot.STREAK]),
        (at(22, 30), []),
    ],
)
def test_windows(now: datetime, expected: list[Slot]) -> None:
    assert slots(schedule(), now) == expected


def test_window_carries_its_scheduled_time() -> None:
    assert due_slots(schedule(), at(19, 10)) == [SlotWindow(Slot.REMINDER, at(19))]


def test_late_reminder_gives_way_to_the_streak_slot() -> None:
    prefs = schedule(time(21))
    assert slots(prefs, at(21, 29, 59)) == [Slot.REMINDER]
    assert slots(prefs, at(21, 30)) == [Slot.STREAK]


@pytest.mark.parametrize("activated", [at(18), at(19)])
def test_activation_until_the_reminder_time_is_notified_the_same_day(activated: datetime) -> None:
    prefs = schedule(activated_at=activated, schedule_updated_at=activated)
    assert slots(prefs, at(18, 59)) == []
    assert slots(prefs, at(19)) == [Slot.REMINDER]


def test_activation_after_the_reminder_time_keeps_only_the_streak_slot() -> None:
    prefs = schedule(activated_at=at(20), schedule_updated_at=at(20))
    assert slots(prefs, at(20)) == []
    assert slots(prefs, at(21, 30)) == [Slot.STREAK]


def test_time_changed_to_a_past_hour_waits_until_tomorrow() -> None:
    prefs = schedule(time(19), schedule_updated_at=at(19, 10))
    assert slots(prefs, at(19, 15)) == []
    tomorrow = TODAY + timedelta(days=1)
    assert slots(prefs, at(19, day=tomorrow)) == [Slot.REMINDER]


def test_activation_after_the_streak_time_sends_nothing_today() -> None:
    prefs = schedule(activated_at=at(21, 31), schedule_updated_at=at(21, 31))
    assert slots(prefs, at(21, 32)) == []


def test_day_is_the_brasilia_one_when_utc_has_already_turned() -> None:
    now = datetime(2026, 12, 24, 0, 40, tzinfo=UTC)  # 21h40 do dia 23 em Brasília
    assert due_slots(schedule(), now) == [SlotWindow(Slot.STREAK, at(21, 30))]


def test_validity_and_retry_deadline() -> None:
    reminder_end = validity(Slot.REMINDER, NoticeKind.DAILY, TODAY)
    merged_end = validity(Slot.REMINDER, NoticeKind.STREAK, TODAY)
    assert reminder_end == at(21, 30)
    assert merged_end == at(0, day=TODAY + timedelta(days=1))
    assert retry_deadline(at(19), reminder_end) == at(20)
    assert retry_deadline(at(21), reminder_end) == at(21, 30)


# --- Decisão ---


@pytest.mark.parametrize("slot", list(Slot))
def test_studied_today_is_never_notified(slot: Slot) -> None:
    assert decide(slot, EVENING, state(studied_today=True, streak=5)) is None


def test_first_word_on_the_first_slot() -> None:
    assert decide(Slot.REMINDER, EVENING, no_terms()) == Notice(
        NoticeKind.FIRST_WORD, "first_word", "/capture"
    )


@pytest.mark.parametrize(("days", "sent"), [(d, d in (2, 6)) for d in range(1, 10)])
def test_first_word_repeats_on_third_and_seventh_days(days: int, sent: bool) -> None:
    notice = decide(Slot.REMINDER, EVENING, no_terms(first_word_day=ago(days)))
    assert (notice is not None) is sent


def test_adding_a_term_ends_the_first_word_sequence() -> None:
    notice = decide(Slot.REMINDER, EVENING, state(first_word_day=ago(2)))
    assert notice is not None and notice.kind is NoticeKind.DAILY


def test_no_first_word_for_someone_who_already_studied() -> None:
    assert decide(Slot.REMINDER, EVENING, no_terms(last_study_day=ago(1))) is None


@pytest.mark.parametrize(
    ("cards", "can_practice", "text_key", "target"),
    [
        (3, True, "daily_cards", "/review"),
        (0, True, "daily_practice", "/practice"),
        (0, False, "daily_generic", "/"),
    ],
)
def test_daily_content_order(cards: int, can_practice: bool, text_key: str, target: str) -> None:
    notice = decide(Slot.REMINDER, EVENING, state(cards=cards, can_practice=can_practice))
    assert notice == Notice(NoticeKind.DAILY, text_key, target)


@pytest.mark.parametrize("reference", ["last_study", "first_term", "activation"])
@pytest.mark.parametrize(
    ("days", "kind"),
    [
        (0, NoticeKind.DAILY),
        (1, NoticeKind.DAILY),
        (2, NoticeKind.DAILY),
        (3, NoticeKind.COMEBACK),
        (4, None),
        (5, None),
        (6, None),
        (7, NoticeKind.COMEBACK),
        (8, None),
        (9, None),
    ],
)
def test_absence_table(reference: str, days: int, kind: NoticeKind | None) -> None:
    facts: dict[str, Any] = {
        "last_study": {"last_study_day": ago(days), "first_term_day": ago(40)},
        "first_term": {"first_term_day": ago(days)},
        "activation": {
            "activated_day": ago(days),
            "last_study_day": ago(20),
            "first_term_day": ago(40),
        },
    }[reference]
    notice = decide(Slot.REMINDER, EVENING, state(**facts))
    assert (notice.kind if notice else None) is kind


def test_comeback_opens_the_home() -> None:
    notice = decide(Slot.REMINDER, EVENING, state(first_term_day=ago(3)))
    assert notice == Notice(NoticeKind.COMEBACK, "comeback", "/")


# --- Ofensiva ---


def danger(**overrides: Any) -> AccountState:
    return state(**({"streak": 2, "last_study_day": ago(1)} | overrides))


def test_streak_of_one_day_is_not_in_danger() -> None:
    assert decide(Slot.STREAK, EVENING, danger(streak=1)) is None


@pytest.mark.parametrize(
    ("cards", "can_practice", "text_key", "target"),
    [
        (3, True, "streak", "/review"),
        (0, True, "streak", "/practice"),
        (0, False, "streak_idle", "/"),
    ],
)
def test_streak_of_two_days_is_notified(
    cards: int, can_practice: bool, text_key: str, target: str
) -> None:
    notice = decide(Slot.STREAK, EVENING, danger(cards=cards, can_practice=can_practice))
    assert notice == Notice(NoticeKind.STREAK, text_key, target)


@pytest.mark.parametrize(
    ("reminder_time", "kind"),
    [
        (time(19, 30), NoticeKind.DAILY),
        (time(20), NoticeKind.STREAK),
        (time(21), NoticeKind.STREAK),
    ],
)
def test_reminder_from_20h_becomes_the_streak_notice(reminder_time: time, kind: NoticeKind) -> None:
    notice = decide(Slot.REMINDER, reminder_time, danger())
    assert notice is not None and notice.kind is kind


def test_late_reminder_without_streak_stays_daily() -> None:
    notice = decide(Slot.REMINDER, time(21), danger(streak=1))
    assert notice is not None and notice.kind is NoticeKind.DAILY


def test_streak_notice_is_not_repeated_at_2130() -> None:
    sent = danger(kinds_today=frozenset({NoticeKind.STREAK}))
    assert decide(Slot.STREAK, time(20), sent) is None


def test_streak_without_terms_is_still_notified() -> None:
    notice = decide(Slot.STREAK, EVENING, no_terms(streak=4, last_study_day=ago(1)))
    assert notice == Notice(NoticeKind.STREAK, "streak_idle", "/")


# --- Ofertas ---


@pytest.mark.parametrize(
    ("enabled", "activated_at", "status"),
    [
        (True, at(8), ReminderStatus.ON),
        (False, at(8), ReminderStatus.OFF),
        (False, None, ReminderStatus.NEVER),
    ],
)
def test_reminder_status(
    enabled: bool, activated_at: datetime | None, status: ReminderStatus
) -> None:
    assert reminder_status(enabled=enabled, activated_at=activated_at) is status


@pytest.mark.parametrize(
    ("status", "count", "days_since", "streak", "offer"),
    [
        (ReminderStatus.NEVER, 0, None, 0, OfferKind.FIRST),
        (ReminderStatus.ON, 0, None, 5, None),
        (ReminderStatus.OFF, 0, None, 5, None),
        (ReminderStatus.NEVER, 1, 2, 3, None),
        (ReminderStatus.NEVER, 1, 3, 2, None),
        (ReminderStatus.NEVER, 1, 3, 3, OfferKind.SECOND),
        (ReminderStatus.NEVER, 2, 30, 30, None),
    ],
)
def test_offers(
    status: ReminderStatus,
    count: int,
    days_since: int | None,
    streak: int,
    offer: OfferKind | None,
) -> None:
    last = None if days_since is None else at(23, 30, day=ago(days_since))
    assert offer_for(status, count, last, streak, at(0, 30)) is offer
