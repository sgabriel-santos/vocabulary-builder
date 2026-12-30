"""Regras puras da revisão: estado do cartão, nota, domínio, sessão, frente e verso. Sem I/O."""

import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Any
from zoneinfo import ZoneInfo

from app.domain.enrichment import CefrLevel, Frequency
from app.domain.terms import unify_quotes
from app.domain.time_zones import local_date


class CardSkill(StrEnum):
    MEANING = "meaning"


class Rating(StrEnum):
    AGAIN = "again"
    HARD = "hard"
    GOOD = "good"
    EASY = "easy"


class Phase(StrEnum):
    LEARNING = "learning"
    REVIEW = "review"
    RELEARNING = "relearning"


class Mastery(StrEnum):
    NEW = "new"
    LEARNING = "learning"
    REVIEW = "review"
    MASTERED = "mastered"
    LEECH = "leech"


class FrontKind(StrEnum):
    OCCURRENCE = "occurrence"
    AI_SENTENCE = "ai_sentence"


class ExerciseType(StrEnum):
    MULTIPLE_CHOICE = "multiple_choice"
    LISTENING = "listening"
    RECOGNITION = "recognition"
    GAP = "gap"


class RatingSource(StrEnum):
    USER = "user"
    AUTO = "auto"


_STEP_PHASES = {Phase.LEARNING, Phase.RELEARNING}


# --- Estado do cartão e nota (RN-004, RN-012) ---


@dataclass(frozen=True)
class SchedulingState:
    """Parte do estado que o agendador (FSRS) lê e devolve."""

    phase: Phase
    step: int | None
    stability: float | None
    difficulty: float | None
    due_at: datetime
    last_review_at: datetime | None


@dataclass(frozen=True)
class CardState:
    scheduling: SchedulingState
    reps: int
    lapses: int
    front_cursor: int

    @property
    def is_new(self) -> bool:
        return self.reps == 0

    def to_snapshot(self) -> dict[str, Any]:
        s = self.scheduling
        return {
            "phase": s.phase.value,
            "step": s.step,
            "stability": s.stability,
            "difficulty": s.difficulty,
            "due_at": _iso_utc(s.due_at),
            "last_review_at": None if s.last_review_at is None else _iso_utc(s.last_review_at),
            "reps": self.reps,
            "lapses": self.lapses,
            "front_cursor": self.front_cursor,
        }

    @classmethod
    def from_snapshot(cls, data: dict[str, Any]) -> CardState:
        last = data["last_review_at"]
        return cls(
            scheduling=SchedulingState(
                phase=Phase(data["phase"]),
                step=data["step"],
                stability=data["stability"],
                difficulty=data["difficulty"],
                due_at=_parse_utc(data["due_at"]),
                last_review_at=None if last is None else _parse_utc(last),
            ),
            reps=data["reps"],
            lapses=data["lapses"],
            front_cursor=data["front_cursor"],
        )


def _iso_utc(value: datetime) -> str:
    if value.tzinfo is None:
        raise ValueError("datetime must be timezone-aware")
    return value.astimezone(UTC).isoformat()


def _parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("datetime must be timezone-aware")
    return parsed.astimezone(UTC)


def apply_grade(before: CardState, rating: Rating, scheduled: SchedulingState) -> CardState:
    """`scheduled` é o resultado do agendador; reps, lapsos e rodízio são contados aqui."""
    lapse = before.scheduling.phase == Phase.REVIEW and rating == Rating.AGAIN
    return CardState(
        scheduling=scheduled,
        reps=before.reps + 1,
        lapses=before.lapses + (1 if lapse else 0),
        front_cursor=before.front_cursor + 1,
    )


# --- Domínio e barras (RN-013, RN-014) ---


def mastery(
    *,
    reps: int,
    phase: Phase,
    stability: float | None,
    lapses: int,
    mastered_days: int,
    leech_lapses: int,
) -> Mastery:
    if reps == 0:
        return Mastery.NEW
    if stability is not None and stability >= mastered_days and phase != Phase.RELEARNING:
        return Mastery.MASTERED
    if lapses >= leech_lapses:
        return Mastery.LEECH
    if phase in _STEP_PHASES:
        return Mastery.LEARNING
    return Mastery.REVIEW


STRENGTH_MAX = 5


def strength(*, reps: int, stability: float | None, mastered_days: int) -> int:
    """0 a 5; as faixas são frações de L/60 (1, 7 e 21), proporcionais ao limiar."""
    if reps == 0:
        return 0
    s = stability or 0.0
    unit = mastered_days / 60
    if s < unit:
        return 1
    if s < 7 * unit:
        return 2
    if s < 21 * unit:
        return 3
    if s < mastered_days:
        return 4
    return STRENGTH_MAX


# --- Configurações de revisão (RF-017, §2.7 do blueprint) ---

RETENTION_MIN = Decimal("0.80")
RETENTION_MAX = Decimal("0.97")
NEW_PER_DAY_MIN, NEW_PER_DAY_MAX = 0, 50
REVIEWS_PER_DAY_MIN, REVIEWS_PER_DAY_MAX = 10, 500
MASTERED_DAYS_MIN, MASTERED_DAYS_MAX = 14, 365
LEECH_LAPSES_MIN, LEECH_LAPSES_MAX = 2, 20

DEFAULT_DESIRED_RETENTION = Decimal("0.90")
DEFAULT_NEW_CARDS_PER_DAY = 10
DEFAULT_REVIEWS_PER_DAY = 100
DEFAULT_MASTERED_STABILITY_DAYS = 60
DEFAULT_LEECH_LAPSES = 5


class ReviewErrorCode(StrEnum):
    INVALID_RETENTION = "invalid_retention"
    INVALID_NEW_PER_DAY = "invalid_new_per_day"
    INVALID_REVIEWS_PER_DAY = "invalid_reviews_per_day"
    INVALID_MASTERED_THRESHOLD = "invalid_mastered_threshold"
    INVALID_LEECH_THRESHOLD = "invalid_leech_threshold"
    INVALID_GAP_PARTS = "invalid_gap_parts"


# Não pode ser frozen: o Python atribui __traceback__ à exceção.
@dataclass(eq=False)
class ReviewInputError(Exception):
    code: ReviewErrorCode
    field: str | None = None

    def __post_init__(self) -> None:
        super().__init__(self.code, self.field)


@dataclass(frozen=True)
class ReviewSettings:
    desired_retention: Decimal = DEFAULT_DESIRED_RETENTION
    new_cards_per_day: int = DEFAULT_NEW_CARDS_PER_DAY
    reviews_per_day: int = DEFAULT_REVIEWS_PER_DAY
    mastered_stability_days: int = DEFAULT_MASTERED_STABILITY_DAYS
    leech_lapses: int = DEFAULT_LEECH_LAPSES


_CENTS = Decimal("0.01")


def validate_review_settings(
    *,
    desired_retention: Decimal,
    mastered_stability_days: int,
    leech_lapses: int,
) -> ReviewSettings:
    try:
        retention_ok = (
            RETENTION_MIN <= desired_retention <= RETENTION_MAX
            and desired_retention == desired_retention.quantize(_CENTS)
        )
    except InvalidOperation:  # NaN, infinito
        retention_ok = False
    if not retention_ok:
        raise ReviewInputError(ReviewErrorCode.INVALID_RETENTION, "desired_retention")

    ranges = (
        (mastered_stability_days, MASTERED_DAYS_MIN, MASTERED_DAYS_MAX,
         ReviewErrorCode.INVALID_MASTERED_THRESHOLD, "mastered_stability_days"),
        (leech_lapses, LEECH_LAPSES_MIN, LEECH_LAPSES_MAX,
         ReviewErrorCode.INVALID_LEECH_THRESHOLD, "leech_lapses"),
    )  # fmt: skip
    for value, low, high, code, field in ranges:
        if not low <= value <= high:
            raise ReviewInputError(code, field)

    return ReviewSettings(
        desired_retention=desired_retention.quantize(_CENTS),
        mastered_stability_days=mastered_stability_days,
        leech_lapses=leech_lapses,
    )


# --- Montagem da sessão e previsão (RN-005 a RN-010, RF-010 a RF-012) ---

ANTICIPATION_WINDOW = timedelta(minutes=20)
RECENT_READY_WINDOW = timedelta(days=7)

_FREQUENCY_RANK = {f: i for i, f in enumerate(Frequency)}
_CEFR_RANK = {c: i for i, c in enumerate(CefrLevel)}


@dataclass(frozen=True)
class CardCandidate:
    """Cartão disponível para a sessão (não suspenso, termo com enriquecimento vigente)."""

    id: uuid.UUID
    phase: Phase
    reps: int
    due_at: datetime
    last_review_at: datetime | None
    term_ready_at: datetime
    frequency: Frequency | None
    cefr_level: CefrLevel | None


@dataclass(frozen=True)
class DayCounters:
    new_done: int = 0
    reviews_done: int = 0
    graded_ids: frozenset[uuid.UUID] = frozenset()  # cartões com nota hoje
    extra_ids: frozenset[uuid.UUID] = frozenset()  # os que têm algum log beyond_goal hoje
    answers: int = 0
    correct: int = 0  # nota != again


@dataclass(frozen=True)
class DayGoal:
    done: int
    total: int
    remaining: int
    beyond: int  # extras ainda disponíveis em "Continuar revisando"


@dataclass(frozen=True)
class SessionSummary:
    total: int
    reviews: int
    new: int
    beyond_limit: int
    done_reviews: int
    done_new: int
    tomorrow_reviews: int
    tomorrow_new: int
    has_any_card: bool
    goal: DayGoal
    answers_today: int
    correct_today: int


@dataclass(frozen=True)
class SessionPlan:
    next_card_id: uuid.UUID | None
    # Cartão que viria depois do próximo, com os mesmos contadores (pré-carregamento, RF-009).
    upcoming_card_id: uuid.UUID | None
    summary: SessionSummary


def order_new(cards: Sequence[CardCandidate], now: datetime) -> list[CardCandidate]:
    """RN-008: recém-prontos (7 dias) primeiro; depois frequência, CEFR e antiguidade."""
    cutoff = now - RECENT_READY_WINDOW
    recent = sorted(
        (c for c in cards if c.term_ready_at >= cutoff),
        key=lambda c: (c.term_ready_at, c.id),
        reverse=True,
    )
    rest = sorted(
        (c for c in cards if c.term_ready_at < cutoff),
        key=lambda c: (
            _FREQUENCY_RANK[c.frequency] if c.frequency is not None else len(_FREQUENCY_RANK),
            _CEFR_RANK[c.cefr_level] if c.cefr_level is not None else len(_CEFR_RANK),
            c.term_ready_at,
            c.id,
        ),
    )
    return recent + rest


def tomorrow_forecast(
    candidates: Sequence[CardCandidate], settings: ReviewSettings, now: datetime, tz: ZoneInfo
) -> tuple[int, int]:
    """RF-012: (revisões vencidas até amanhã no estado atual, novos que entrariam amanhã)."""
    tomorrow = local_date(now, tz) + timedelta(days=1)
    reviews = sum(1 for c in candidates if c.reps > 0 and local_date(c.due_at, tz) <= tomorrow)
    new = min(settings.new_cards_per_day, sum(1 for c in candidates if c.reps == 0))
    return reviews, new


def _relative_overdue(card: CardCandidate, now: datetime) -> float:
    last = card.last_review_at or card.due_at
    interval = max((card.due_at - last).total_seconds(), 1.0)
    return (now - card.due_at).total_seconds() / interval


@dataclass(frozen=True)
class _Queues:
    minute_due: list[CardCandidate]
    minute_ahead: list[CardCandidate]
    reviews: list[CardCandidate]
    new_today: list[CardCandidate]
    beyond_limit: int


def _queues(
    candidates: Sequence[CardCandidate],
    counters: DayCounters,
    settings: ReviewSettings,
    now: datetime,
    tz: ZoneInfo,
    extend: bool,
) -> _Queues:
    today = local_date(now, tz)
    stepping = [c for c in candidates if c.reps > 0 and c.phase in _STEP_PHASES]
    minute_due = sorted((c for c in stepping if c.due_at <= now), key=lambda c: (c.due_at, c.id))
    minute_ahead = sorted(
        (c for c in stepping if now < c.due_at <= now + ANTICIPATION_WINDOW),
        key=lambda c: (c.due_at, c.id),
    )
    day_due = sorted(
        (
            c
            for c in candidates
            if c.reps > 0 and c.phase == Phase.REVIEW and local_date(c.due_at, tz) <= today
        ),
        key=lambda c: (-_relative_overdue(c, now), c.id),
    )
    new = order_new([c for c in candidates if c.reps == 0], now)

    review_room = (
        len(day_due) if extend else max(0, settings.reviews_per_day - counters.reviews_done)
    )
    reviews = day_due[:review_room]
    new_room = max(0, settings.new_cards_per_day - counters.new_done)
    # RN-009: com revisões vencidas acima do saldo do dia, novos não entram. Depois de um extra,
    # só em "Continuar revisando": senão zerar as vencidas reabriria a meta cumprida (RN-005).
    new_allowed = extend or (not counters.extra_ids and len(day_due) <= review_room)
    new_today = new[:new_room] if new_allowed else []
    return _Queues(minute_due, minute_ahead, reviews, new_today, len(day_due) - len(reviews))


def _choose(queues: _Queues, counters: DayCounters) -> CardCandidate | None:
    if queues.minute_due:
        return queues.minute_due[0]
    reviews, new_today = queues.reviews, queues.new_today
    if reviews or new_today:
        return (
            new_today[0]
            if new_today and (not reviews or _new_is_behind(counters, new_today, reviews))
            else reviews[0]
        )
    if queues.minute_ahead:
        return queues.minute_ahead[0]
    return None


def _pick_next(
    candidates: Sequence[CardCandidate],
    counters: DayCounters,
    settings: ReviewSettings,
    now: datetime,
    tz: ZoneInfo,
    extend: bool,
) -> CardCandidate | None:
    return _choose(_queues(candidates, counters, settings, now, tz, extend), counters)


def _queue_ids(queues: _Queues) -> frozenset[uuid.UUID]:
    """Cartões que ainda voltam hoje, incluídos os passos de minutos (mesmo os antecipáveis)."""
    cards = (*queues.minute_due, *queues.minute_ahead, *queues.reviews, *queues.new_today)
    return frozenset(c.id for c in cards)


def goal_queue_ids(
    candidates: Sequence[CardCandidate],
    counters: DayCounters,
    settings: ReviewSettings,
    now: datetime,
    tz: ZoneInfo,
) -> frozenset[uuid.UUID]:
    """Fila do modo normal: o que não está nela só aparece em "Continuar revisando"."""
    return _queue_ids(_queues(candidates, counters, settings, now, tz, extend=False))


def day_goal(
    candidates: Sequence[CardCandidate],
    counters: DayCounters,
    settings: ReviewSettings,
    now: datetime,
    tz: ZoneInfo,
) -> DayGoal:
    """RN-005: cartões distintos da fila do dia, sem os extras."""
    queues = _queues(candidates, counters, settings, now, tz, extend=False)
    queue = _queue_ids(queues)
    remaining = queue - counters.extra_ids
    done = counters.graded_ids - counters.extra_ids - remaining
    beyond = queues.beyond_limit + len(queue & counters.extra_ids)
    return DayGoal(len(done), len(done) + len(remaining), len(remaining), beyond)


def plan_session(
    candidates: Sequence[CardCandidate],
    counters: DayCounters,
    settings: ReviewSettings,
    now: datetime,
    tz: ZoneInfo,
    *,
    extend: bool = False,
) -> SessionPlan:
    queues = _queues(candidates, counters, settings, now, tz, extend)
    next_card = _choose(queues, counters)
    upcoming = (
        None
        if next_card is None
        else _pick_next(
            [c for c in candidates if c.id != next_card.id], counters, settings, now, tz, extend
        )
    )

    minute_due, reviews, new_today = queues.minute_due, queues.reviews, queues.new_today
    ahead_served = len(queues.minute_ahead) if not (minute_due or reviews or new_today) else 0
    tomorrow_reviews, tomorrow_new = tomorrow_forecast(candidates, settings, now, tz)
    summary = SessionSummary(
        total=len(minute_due) + len(reviews) + len(new_today) + ahead_served,
        reviews=len(minute_due) + len(reviews) + ahead_served,
        new=len(new_today),
        beyond_limit=queues.beyond_limit,
        done_reviews=counters.reviews_done,
        done_new=counters.new_done,
        tomorrow_reviews=tomorrow_reviews,
        tomorrow_new=tomorrow_new,
        has_any_card=bool(candidates),
        goal=day_goal(candidates, counters, settings, now, tz),
        answers_today=counters.answers,
        correct_today=counters.correct,
    )
    return SessionPlan(
        None if next_card is None else next_card.id,
        None if upcoming is None else upcoming.id,
        summary,
    )


def _new_is_behind(
    counters: DayCounters, new_today: list[CardCandidate], reviews: list[CardCandidate]
) -> bool:
    """RN-006: intercala novos pela proporção do dia já feita de cada tipo."""
    new_total = counters.new_done + len(new_today)
    reviews_total = counters.reviews_done + len(reviews)
    return counters.new_done / new_total < counters.reviews_done / reviews_total


# --- Frente e verso (RN-001, RN-002) ---


@dataclass(frozen=True)
class OccurrenceSource:
    id: uuid.UUID
    context_sentence: str | None
    captured_at: datetime
    sense_index: int | None
    original_text: str
    translation: str | None = None
    # Capturada escrevendo em português: o usuário disse qual sentido quer (F-24, RN-005).
    has_intent: bool = False


@dataclass(frozen=True)
class AiSentenceSource:
    id: uuid.UUID
    text: str
    translation_pt: str | None
    sense_index: int | None
    position: int
    used_form: str | None = None


@dataclass(frozen=True)
class SenseContent:
    part_of_speech: str
    definition: str
    translation_pt: str


@dataclass(frozen=True)
class FrontChoice:
    kind: FrontKind
    ref_id: uuid.UUID
    text: str
    sense_index: int | None
    translation: str | None
    forms: tuple[str, ...]
    exact: bool = False


def select_front(
    cursor: int,
    occurrences: Sequence[OccurrenceSource],
    ai_sentences: Sequence[AiSentenceSource],
    ai_forms: Sequence[str],
) -> FrontChoice | None:
    """Rodízio: frases de contexto; sem nenhuma, frases da IA; sem nenhuma, só o termo.

    Entre as frases da IA, só as dos sentidos pretendidos, quando houver alguma.

    `ai_forms`: forma canônica, flexões e texto do termo. Frases próprias não entram.
    """
    with_sentence = sorted(
        (o for o in occurrences if o.context_sentence and o.context_sentence.strip()),
        key=lambda o: (o.captured_at, o.id),
    )
    sources: list[FrontChoice] = [
        FrontChoice(
            kind=FrontKind.OCCURRENCE,
            ref_id=o.id,
            text=o.context_sentence or "",
            sense_index=o.sense_index,
            translation=o.translation,
            forms=(o.original_text,),
        )
        for o in with_sentence
    ]
    if not sources:
        intended = {o.sense_index for o in occurrences if o.has_intent} - {None}
        candidates = [s for s in ai_sentences if s.sense_index in intended] or ai_sentences
        sources = [
            FrontChoice(
                kind=FrontKind.AI_SENTENCE,
                ref_id=s.id,
                text=s.text,
                sense_index=s.sense_index,
                translation=s.translation_pt,
                forms=(s.used_form,) if s.used_form else tuple(ai_forms),
                exact=bool(s.used_form),
            )
            for s in sorted(candidates, key=lambda s: (s.position, s.id))
        ]
    if not sources:
        return None
    return sources[cursor % len(sources)]


def find_highlight(
    sentence: str, forms: Sequence[str], *, exact: bool = False
) -> tuple[int, int] | None:
    """Trecho `[start, end)` da 1ª forma encontrada, da mais longa para a mais curta.

    `exact`: a forma é o trecho literal da frase (`used_form`, já validado como substring);
    sem fronteira de palavra, pois em coreano a partícula cola no radical.
    """
    # unify_quotes troca um caractere por outro: os índices continuam valendo na frase original.
    haystack = unify_quotes(sentence)
    unique = {unify_quotes(f.strip()) for f in forms if f.strip()}
    candidates = sorted(unique, key=lambda f: (-len(f), f))
    for form in candidates:
        # Lookarounds em vez de \b: funcionam com formas que começam ou terminam em pontuação.
        pattern = re.escape(form) if exact else rf"(?<!\w){re.escape(form)}(?!\w)"
        match = re.search(pattern, haystack, re.IGNORECASE)
        if match:
            return match.start(), match.end()
    return None


@dataclass(frozen=True)
class BackSense:
    index: int
    content: SenseContent
    example: AiSentenceSource | None


@dataclass(frozen=True)
class BackLayout:
    highlighted_sense: int | None
    sentence_translation: str | None
    reprocess_hint: bool
    senses: tuple[BackSense, ...]


def back_layout(
    senses: Sequence[SenseContent],
    choice: FrontChoice | None,
    ai_sentences: Sequence[AiSentenceSource],
    highlight_sense: int | None = None,
) -> BackLayout:
    sense = highlight_sense
    if sense is None and choice is not None:
        sense = choice.sense_index
    highlighted = sense if sense is not None and 0 <= sense < len(senses) else None
    order = list(range(len(senses)))
    if highlighted is not None:
        order.remove(highlighted)
        order.insert(0, highlighted)

    front_ref = choice.ref_id if choice and choice.kind == FrontKind.AI_SENTENCE else None
    examples: dict[int, AiSentenceSource] = {}
    for s in sorted(ai_sentences, key=lambda s: (s.position, s.id)):
        if s.sense_index is not None and s.id != front_ref:
            examples.setdefault(s.sense_index, s)

    is_ai = choice is not None and choice.kind == FrontKind.AI_SENTENCE
    return BackLayout(
        highlighted_sense=highlighted,
        sentence_translation=choice.translation if choice else None,
        reprocess_hint=is_ai and sense is None,
        senses=tuple(BackSense(i, senses[i], examples.get(i)) for i in order),
    )
