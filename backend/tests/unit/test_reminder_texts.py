from datetime import date, timedelta
from typing import Any

import pytest

from app.domain.languages import Language
from app.domain.reminder_texts import TEXTS, PushMessage, pick_variant, render
from app.domain.reminders import AccountState, Notice, NoticeKind

TODAY = date(2026, 12, 23)


def state(**overrides: Any) -> AccountState:
    fields: dict[str, Any] = {
        "today": TODAY,
        "studied_today": False,
        "streak": 8,
        "last_study_day": None,
        "first_term_day": TODAY,
        "activated_day": TODAY,
        "first_word_day": None,
        "kinds_today": frozenset(),
        "cards": 12,
        "can_practice": True,
        "language": Language.EN,
    }
    return AccountState(**(fields | overrides))


def messages(text_key: str, account: AccountState) -> list[tuple[str, str]]:
    notice = Notice(NoticeKind.DAILY, text_key, "/x")
    rendered = [render(notice, account, i) for i in range(len(TEXTS[text_key]))]
    return [(m.title, m.body) for m in rendered]


def test_render_carries_the_target() -> None:
    notice = Notice(NoticeKind.DAILY, "daily_cards", "/review")
    assert render(notice, state(), 0) == PushMessage(
        "12 cartões esperando por você", "Vamos estudar um pouco de inglês?", "/review"
    )


def test_plural_and_singular_card_texts() -> None:
    assert messages("daily_cards", state()) == [
        ("12 cartões esperando por você", "Vamos estudar um pouco de inglês?"),
        ("Uns minutinhos de inglês hoje?", "Seus 12 cartões estão prontos."),
        ("Hora do inglês", "12 cartões para hoje."),
    ]
    assert messages("daily_cards", state(cards=1)) == [
        ("1 cartão esperando por você", "Vamos estudar um pouco de inglês?"),
        ("Uns minutinhos de inglês hoje?", "Seu cartão está pronto."),
        ("Hora do inglês", "1 cartão para hoje."),
    ]


@pytest.mark.parametrize(("language", "name"), [(Language.EN, "inglês"), (Language.KO, "coreano")])
def test_every_text_names_the_active_language(language: Language, name: str) -> None:
    for text_key in TEXTS:
        for title, body in messages(text_key, state(language=language)):
            assert "{" not in title + body
            if language is Language.KO:
                assert "inglês" not in title + body
    assert messages("first_word", state(language=language))[0][0] == (
        f"Que palavra em {name} você quer aprender?"
    )


def test_every_type_has_three_variants_except_the_idle_streak() -> None:
    assert {key: len(texts) for key, texts in TEXTS.items() if len(texts) != 3} == {
        "streak_idle": 1
    }


def test_streak_texts_with_cards() -> None:
    assert messages("streak", state()) == [
        ("Sua ofensiva de 8 dias termina hoje", "Revise pelo menos um cartão para continuar."),
        ("Você já estudou 8 dias seguidos", "Ainda dá tempo de manter a ofensiva hoje."),
        ("Falta pouco para 9 dias de ofensiva", "Faça uma revisão rápida e chegue lá hoje."),
    ]


def test_streak_without_cards_points_to_practice() -> None:
    assert [body for _, body in messages("streak", state(cards=0))] == [
        "Escreva uma frase em inglês para continuar.",
        "Ainda dá tempo de manter a ofensiva hoje.",
        "Escreva uma frase em inglês e chegue lá hoje.",
    ]


def test_idle_streak_has_a_single_text() -> None:
    assert messages("streak_idle", state(cards=0, can_practice=False)) == [
        ("Você já estudou 8 dias seguidos", "Ainda dá tempo de manter a ofensiva hoje.")
    ]


def test_all_variants_go_out_before_one_repeats() -> None:
    last_used: dict[int, date] = {}
    picked = []
    for day in range(7):
        variant = pick_variant(3, last_used)
        picked.append(variant)
        last_used[variant] = TODAY + timedelta(days=day)
    assert picked == [0, 1, 2, 0, 1, 2, 0]


def test_unused_variant_comes_before_the_oldest_one() -> None:
    assert pick_variant(3, {0: TODAY - timedelta(days=9), 2: TODAY}) == 1
    assert pick_variant(1, {0: TODAY}) == 0
