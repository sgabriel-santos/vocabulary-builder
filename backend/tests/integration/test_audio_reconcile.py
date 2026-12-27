"""Reconciliação da fila de áudio (RF-001 a RF-003, RF-011, RN-001, RN-002)."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import delete, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import (
    AudioClip,
    ExampleSentence,
    Occurrence,
    PracticeRound,
    Term,
    User,
)
from app.application.audio.reconcile import reconcile_audio
from app.application.enrichment.merge import merge_terms
from app.domain.audio import AudioConfig, AudioStatus, storage_key
from app.domain.enrichment import BUSINESS_TZ, SentenceOrigin
from app.domain.exercises import MaterialStatus
from app.domain.languages import Language
from app.domain.terms import TermStatus
from tests.factories import (
    make_audio_clip,
    make_card_in_tier,
    make_enrichment,
    make_gap_sentence,
    make_practice_attempt,
    make_practice_round,
    make_term,
)
from tests.fakes.clock import FakeClock

VOICE = "en-US-Chirp3-HD-Achird"
NOW = datetime(2026, 12, 7, 15, tzinfo=UTC)


async def _user(db: AsyncSession, email: str = "reconcile@example.com") -> User:
    user = User(email=email, password_hash="x")
    db.add(user)
    await db.flush()
    return user


async def _enriched(
    db: AsyncSession, user: User, term_text: str, *, context: str | None = None
) -> Term:
    term = await make_term(db, user, term_text, occurrences=1, context_sentence=context)
    term.status = TermStatus.READY
    await make_enrichment(db, term)
    return term


async def _sentence(
    db: AsyncSession,
    term: Term,
    sentence: str,
    origin: SentenceOrigin = SentenceOrigin.AI_GENERATED,
) -> ExampleSentence:
    row = ExampleSentence(term_id=term.id, text=sentence, origin=origin)
    db.add(row)
    await db.flush()
    return row


async def _clips(db: AsyncSession) -> dict[tuple[uuid.UUID, str], AudioClip]:
    rows = await db.scalars(select(AudioClip).execution_options(populate_existing=True))
    return {(clip.user_id, clip.text): clip for clip in rows}


async def _texts(db: AsyncSession, user: User) -> set[str]:
    return {text for user_id, text in await _clips(db) if user_id == user.id}


def _config(en: str | None = VOICE, ko: str | None = None) -> AudioConfig:
    return AudioConfig(
        voices={Language.EN: en, Language.KO: ko},
        usd_per_mchar=Decimal("30"),
        free_chars_per_month=900_000,
        stop_at_free_tier=True,
        retry_base_seconds=0,
        config_error_pause_seconds=0,
    )


async def _reconcile(db: AsyncSession, config: AudioConfig | None = None) -> list[str]:
    return await reconcile_audio(db, config or _config(), NOW)


async def test_enriched_term_queues_term_sentences_and_contexts(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _enriched(db_session, user, "give up", context="He gave up smoking.")
    await _sentence(db_session, term, "Never give up.")
    await _sentence(db_session, term, "I won't give up on you.", SentenceOrigin.USER_WRITTEN)

    assert await _reconcile(db_session) == []

    clips = await _clips(db_session)
    assert {t for _, t in clips} == {
        "give up",
        "He gave up smoking.",
        "Never give up.",
        "I won't give up on you.",
    }
    for clip in clips.values():
        assert (clip.voice, clip.status, clip.attempts) == (VOICE, "pending", 0)
        assert clip.queued_at == NOW and clip.processing_id is None


@pytest.mark.parametrize("status", [TermStatus.PENDING, TermStatus.FAILED, TermStatus.UNRECOGNIZED])
async def test_term_without_enrichment_has_no_audio(
    db_session: AsyncSession, status: TermStatus
) -> None:
    user = await _user(db_session)
    term = await make_term(
        db_session, user, "give up", occurrences=1, context_sentence="He gave up."
    )
    term.status = status
    await _sentence(db_session, term, "Mine.", SentenceOrigin.USER_WRITTEN)

    await _reconcile(db_session)

    assert await _clips(db_session) == {}


@pytest.mark.parametrize("status", [TermStatus.PENDING, TermStatus.ENRICHING, TermStatus.FAILED])
async def test_term_keeping_its_enrichment_keeps_audio(
    db_session: AsyncSession, status: TermStatus
) -> None:
    user = await _user(db_session)
    term = await _enriched(db_session, user, "give up")
    await _reconcile(db_session)
    before = await _clips(db_session)

    term.status = status  # reprocessando, ou falhou depois de já ter sido `ready`
    await db_session.flush()
    await _reconcile(db_session)

    assert {k: c.id for k, c in (await _clips(db_session)).items()} == {
        k: c.id for k, c in before.items()
    }


async def test_occurrence_without_context_and_blank_texts_are_ignored(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    term = await _enriched(db_session, user, "give up")  # ocorrência sem frase
    db_session.add(
        Occurrence(
            term_id=term.id, original_text="give up", context_sentence="   ", captured_at=NOW
        )
    )
    await db_session.flush()

    await _reconcile(db_session)

    assert await _texts(db_session, user) == {"give up"}


async def test_same_text_in_several_places_shares_one_clip(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    first = await _enriched(db_session, user, "give up", context="  Don't give up. ")
    second = await _enriched(db_session, user, "carry on")
    await _sentence(db_session, first, "Don't give up.", SentenceOrigin.USER_WRITTEN)
    await _sentence(db_session, second, "Don't give up.")

    await _reconcile(db_session)

    assert await _texts(db_session, user) == {"give up", "carry on", "Don't give up."}


async def test_second_run_changes_nothing(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _enriched(db_session, user, "give up", context="He gave up.")
    await _sentence(db_session, term, "Never give up.")
    await _reconcile(db_session)
    before = {k: (c.id, c.queued_at) for k, c in (await _clips(db_session)).items()}

    assert await reconcile_audio(db_session, _config(), datetime(2026, 12, 8, tzinfo=UTC)) == []

    assert {k: (c.id, c.queued_at) for k, c in (await _clips(db_session)).items()} == before


async def test_edited_user_sentence_replaces_its_clip(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _enriched(db_session, user, "give up")
    sentence = await _sentence(db_session, term, "Old text.", SentenceOrigin.USER_WRITTEN)
    await _reconcile(db_session)
    old = (await _clips(db_session))[(user.id, "Old text.")]
    old.status = AudioStatus.READY
    await db_session.flush()

    sentence.text = "New text."
    await db_session.flush()
    removed = await _reconcile(db_session)

    assert removed == [storage_key(user.id, old.id)]
    clips = await _clips(db_session)
    assert (user.id, "Old text.") not in clips
    assert clips[(user.id, "New text.")].status == "pending"


async def test_deleted_sentence_and_occurrence_lose_their_clips(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _enriched(db_session, user, "give up", context="He gave up.")
    sentence = await _sentence(db_session, term, "Mine.", SentenceOrigin.USER_WRITTEN)
    await _reconcile(db_session)

    await db_session.delete(sentence)
    await db_session.execute(delete(Occurrence).where(Occurrence.term_id == term.id))
    await _reconcile(db_session)

    assert await _texts(db_session, user) == {"give up"}


async def test_deleted_term_loses_all_its_clips(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _enriched(db_session, user, "give up", context="He gave up.")
    await _sentence(db_session, term, "Never give up.")
    await _enriched(db_session, user, "carry on")
    await _reconcile(db_session)

    await db_session.execute(delete(Term).where(Term.id == term.id))
    await _reconcile(db_session)

    assert await _texts(db_session, user) == {"carry on"}


async def test_reprocessing_swaps_ai_sentences_and_keeps_the_rest(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    term = await _enriched(db_session, user, "give up", context="He gave up.")
    await _sentence(db_session, term, "Old AI sentence.")
    await _sentence(db_session, term, "Mine.", SentenceOrigin.USER_WRITTEN)
    await _reconcile(db_session)
    kept = {k: c.id for k, c in (await _clips(db_session)).items() if k[1] != "Old AI sentence."}

    # O que `apply_result` faz com as frases: troca todas as da IA, mantém as próprias.
    await db_session.execute(
        delete(ExampleSentence).where(ExampleSentence.origin == SentenceOrigin.AI_GENERATED)
    )
    await _sentence(db_session, term, "New AI sentence.")
    await _reconcile(db_session)

    clips = await _clips(db_session)
    assert set(clips) == set(kept) | {(user.id, "New AI sentence.")}
    assert all(clips[k].id == clip_id for k, clip_id in kept.items())


async def test_merge_keeps_moved_texts_and_drops_the_absorbed_ones(
    db_session: AsyncSession, fake_clock: FakeClock
) -> None:
    user = await _user(db_session)
    target = await _enriched(db_session, user, "give up")
    absorbed = await _enriched(db_session, user, "gave up", context="He gave up smoking.")
    await _sentence(db_session, absorbed, "Absorbed AI sentence.")
    await _sentence(db_session, absorbed, "I gave up too.", SentenceOrigin.USER_WRITTEN)
    absorbed.merge_target_id = target.id
    await db_session.flush()
    await _reconcile(db_session)
    before = await _clips(db_session)

    await merge_terms(
        db_session,
        fake_clock,
        user_id=user.id,
        absorbed_id=absorbed.id,
        target_id=target.id,
        target_text=target.text,
        tz=BUSINESS_TZ,
        audio_config=_config(),
    )
    await _reconcile(db_session)

    clips = await _clips(db_session)
    assert {t for _, t in clips} == {"give up", "He gave up smoking.", "I gave up too."}
    for moved in ("He gave up smoking.", "I gave up too."):
        assert clips[(user.id, moved)].id == before[(user.id, moved)].id


async def test_voice_change_requeues_everything(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await _enriched(db_session, user, "give up", context="He gave up.")
    await _reconcile(db_session)
    old_ids = {c.id for c in (await _clips(db_session)).values()}

    await _reconcile(db_session, _config("en-US-Chirp3-HD-Charon"))

    clips = await _clips(db_session)
    assert {t for _, t in clips} == {"give up", "He gave up."}
    assert {c.voice for c in clips.values()} == {"en-US-Chirp3-HD-Charon"}
    assert not old_ids & {c.id for c in clips.values()}


async def test_only_ready_clips_return_file_keys(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    ready = await make_audio_clip(db_session, user, "ready", status=AudioStatus.READY)
    for status in (AudioStatus.PENDING, AudioStatus.GENERATING, AudioStatus.FAILED):
        await make_audio_clip(db_session, user, status.value, status=status)

    removed = await _reconcile(db_session)

    assert removed == [storage_key(user.id, ready.id)]
    assert await _clips(db_session) == {}


async def test_users_are_isolated(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    other = await _user(db_session, "other@example.com")
    mine = await _enriched(db_session, user, "give up")
    await _enriched(db_session, other, "give up")
    await _reconcile(db_session)
    assert len(await _clips(db_session)) == 2

    await db_session.execute(delete(Term).where(Term.id == mine.id))
    await _reconcile(db_session)

    assert set(await _clips(db_session)) == {(other.id, "give up")}


async def test_identity_is_stable_for_accents_curly_quotes_and_edge_whitespace(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    sentence = "\u201cCafé\u201d — it\u2019s a naïve résumé…"
    term = await _enriched(db_session, user, "naïve", context=f"\u00a0{sentence}\n")
    await _sentence(db_session, term, f"\t{sentence} ", SentenceOrigin.USER_WRITTEN)

    await _reconcile(db_session)
    first = await _clips(db_session)
    assert await _reconcile(db_session) == []
    second = await _clips(db_session)

    assert set(first) == {(user.id, "naïve"), (user.id, sentence)}
    assert {k: c.id for k, c in second.items()} == {k: c.id for k, c in first.items()}
    # O hash gravado (Python) é o mesmo que o Postgres calcula sobre o texto em UTF-8.
    mismatches = await db_session.scalar(
        text("SELECT count(*) FROM audio_clips WHERE text_hash <> sha256(convert_to(text, 'UTF8'))")
    )
    assert mismatches == 0


async def test_clip_status_changes_do_not_affect_reconciliation(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await _enriched(db_session, user, "give up")
    await _reconcile(db_session)
    await db_session.execute(update(AudioClip).values(status=AudioStatus.FAILED, attempts=3))

    assert await _reconcile(db_session) == []
    clip = (await _clips(db_session))[(user.id, "give up")]
    assert (clip.status, clip.attempts) == ("failed", 3)


# --- Versão sugerida da prática (RN-011 e RF-017 da E5) ---


async def test_practice_suggestion_is_kept_while_the_attempt_exists(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    term = await make_term(db_session, user, "give up")  # sem enriquecimento: sem áudio próprio
    practice_round = await make_practice_round(db_session, user, [term])
    await make_practice_attempt(db_session, practice_round, suggested_text="  I gave up.  ")
    ready = await make_audio_clip(db_session, user, "I gave up.", status=AudioStatus.READY)

    assert await _reconcile(db_session) == []

    assert await _texts(db_session, user) == {"I gave up."}
    assert (await _clips(db_session))[(user.id, "I gave up.")].id == ready.id


async def test_deleting_the_round_removes_the_suggestion_clip_and_file(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    term = await make_term(db_session, user, "give up")
    practice_round = await make_practice_round(db_session, user, [term])
    await make_practice_attempt(db_session, practice_round, suggested_text="I gave up.")
    clip = await make_audio_clip(db_session, user, "I gave up.", status=AudioStatus.READY)

    await db_session.execute(delete(PracticeRound).where(PracticeRound.id == practice_round.id))

    assert await _reconcile(db_session) == [storage_key(user.id, clip.id)]
    assert await _clips(db_session) == {}


async def test_suggestion_equal_to_an_example_sentence_shares_one_clip(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    term = await _enriched(db_session, user, "give up")
    await _sentence(db_session, term, "Never give up.")
    practice_round = await make_practice_round(db_session, user, [term])
    await make_practice_attempt(db_session, practice_round, suggested_text="Never give up.")

    await _reconcile(db_session)

    assert await _texts(db_session, user) == {"give up", "Never give up."}


KO_VOICE = "ko-KR-Chirp3-HD-Achernar"


async def _ko_enriched(db: AsyncSession, user: User, term_text: str) -> Term:
    term = await make_term(db, user, term_text, language=Language.KO)
    term.status = TermStatus.READY
    await make_enrichment(db, term)
    return term


async def test_each_language_is_queued_with_its_own_voice(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await _enriched(db_session, user, "give up")
    await _ko_enriched(db_session, user, "포기하다")

    await _reconcile(db_session, _config(ko=KO_VOICE))

    clips = await _clips(db_session)
    assert clips[(user.id, "give up")].voice == VOICE
    assert clips[(user.id, "포기하다")].voice == KO_VOICE


async def test_changing_the_korean_voice_replaces_only_korean_clips(
    db_session: AsyncSession,
) -> None:
    user = await _user(db_session)
    await _enriched(db_session, user, "give up")
    await _ko_enriched(db_session, user, "포기하다")
    await _reconcile(db_session, _config(ko=KO_VOICE))
    before = await _clips(db_session)

    await _reconcile(db_session, _config(ko="ko-KR-Chirp3-HD-Other"))

    after = await _clips(db_session)
    assert after[(user.id, "give up")].id == before[(user.id, "give up")].id
    assert after[(user.id, "포기하다")].id != before[(user.id, "포기하다")].id
    assert after[(user.id, "포기하다")].voice == "ko-KR-Chirp3-HD-Other"


async def test_language_without_voice_gets_no_clips(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    await _enriched(db_session, user, "give up")
    await _ko_enriched(db_session, user, "포기하다")

    await _reconcile(db_session, _config(ko=None))

    assert {t for _, t in await _clips(db_session)} == {"give up"}


async def test_gap_sentences_audio_unused_ready_and_last_used(db_session: AsyncSession) -> None:
    user = await _user(db_session)
    term = await _enriched(db_session, user, "give up")
    card = await make_card_in_tier(db_session, term, 3)
    await make_gap_sentence(db_session, card, text="Old used.", used_at=NOW - timedelta(days=9))
    await make_gap_sentence(db_session, card, text="Last used.", used_at=NOW - timedelta(days=2))
    await make_gap_sentence(db_session, card, text="Unused ready.")
    await make_gap_sentence(db_session, card, status=MaterialStatus.PENDING)

    await _reconcile(db_session)

    assert await _texts(db_session, user) == {"give up", "Last used.", "Unused ready."}
