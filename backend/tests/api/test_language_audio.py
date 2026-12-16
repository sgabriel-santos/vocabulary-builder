"""A voz do áudio vem do idioma do item, não do idioma ativo (F-21: RF-014)."""

from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import AudioClip, User
from app.api.deps import audio_config
from app.application.languages.profile import add_language, switch_language
from app.core.config import Settings
from app.core.container import get_audio_config
from app.domain.audio import AudioStatus
from app.domain.enrichment import CefrLevel
from app.domain.languages import Language
from tests.factories import (
    make_audio_clip,
    make_card,
    make_enrichment,
    make_practice_attempt,
    make_practice_round,
    make_term,
)
from tests.fakes.clock import FakeClock

KO_VOICE = "ko-KR-Chirp3-HD-Achernar"
EN_VOICE = "en-US-Chirp3-HD-Achird"
SESSION = "/api/v1/review/session"


async def _clips(db: AsyncSession, user: User, text: str) -> tuple[AudioClip, AudioClip]:
    korean = await make_audio_clip(db, user, text, voice=KO_VOICE, status=AudioStatus.READY)
    decoy = await make_audio_clip(db, user, text, voice=EN_VOICE, status=AudioStatus.READY)
    return korean, decoy


async def _korean_term(db: AsyncSession, user: User, text: str, *, card: bool = False) -> None:
    term = await make_term(db, user, text, language=Language.KO)
    await make_enrichment(db, term)
    if card:
        await make_card(db, term)


def _ref(clip: AudioClip) -> dict[str, str]:
    return {"status": "ready", "clip_id": str(clip.id)}


async def test_term_detail_uses_the_korean_voice(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "사과", language=Language.KO)
    await make_enrichment(db_session, term)
    korean, _ = await _clips(db_session, user, "사과")

    body = (await auth_client.get(f"/api/v1/terms/{term.id}")).json()

    assert body["audio"] == _ref(korean)


async def test_card_and_upcoming_use_the_korean_voice(
    auth_client: AsyncClient, db_session: AsyncSession, fake_clock: FakeClock, user: User
) -> None:
    await add_language(db_session, fake_clock, user.id, Language.KO, CefrLevel.B1)
    await switch_language(db_session, fake_clock, user.id, Language.KO)
    korean_a, _ = await _clips(db_session, user, "사과")
    korean_b, _ = await _clips(db_session, user, "바나나")
    await _korean_term(db_session, user, "사과", card=True)
    await _korean_term(db_session, user, "바나나", card=True)

    body = (await auth_client.get(SESSION)).json()

    assert body["card"]["exercise"]["term"]["audio"] in (_ref(korean_a), _ref(korean_b))
    assert body["upcoming_audio"] == [
        _ref(korean_b)
        if body["card"]["exercise"]["term"]["audio"] == _ref(korean_a)
        else _ref(korean_a)
    ]


async def test_round_history_uses_the_korean_voice(
    auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "사과", language=Language.KO)
    practice_round = await make_practice_round(db_session, user, [term], language=Language.KO)
    await make_practice_attempt(
        db_session,
        practice_round,
        text="사과를 먹어요",
        term_count=1,
        suggested_text="사과를 먹어요.",
    )
    korean, _ = await _clips(db_session, user, "사과를 먹어요.")

    body = (await auth_client.get(f"/api/v1/practice/rounds/{practice_round.id}")).json()

    assert body["attempts"][0]["suggested_audio"] == _ref(korean)


async def test_korean_without_voice_is_failed_without_clip(
    app: FastAPI, auth_client: AsyncClient, db_session: AsyncSession, user: User
) -> None:
    term = await make_term(db_session, user, "사과", language=Language.KO)
    await make_enrichment(db_session, term)
    await _clips(db_session, user, "사과")
    app.dependency_overrides[audio_config] = lambda: get_audio_config(
        Settings(_secrets_dir=None, tts_voice_ko=None)
    )

    body = (await auth_client.get(f"/api/v1/terms/{term.id}")).json()

    assert body["audio"] == {"status": "failed", "clip_id": None}
