"""Regras puras da escada de exercícios: degrau, escolha, múltipla escolha e lacuna. Sem I/O."""

import random
import re
import unicodedata
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.domain.languages import Language
from app.domain.review import ExerciseType, Phase, Rating, SenseContent
from app.domain.terms import collapse_ws, nfc, unify_quotes

DISTRACTOR_COUNT = 3
OPTION_COUNT = 4
# Diferença de tamanho aceita entre a opção certa e uma errada: o maior dos dois.
OPTION_LENGTH_SLACK = 6
OPTION_LENGTH_RATIO = 0.4
GAP_PARTS_MIN, GAP_PARTS_MAX = 1, 3
GAP_ANSWER_MAX = 100
TYPO_MIN_LETTERS = 4
TYPO_MIN_SYLLABLES_KO = 2
PREVIOUS_GAP_SENTENCES = 5


class GapResult(StrEnum):
    CORRECT = "correct"
    CLOSE_FORM = "close_form"
    CLOSE_TYPO = "close_typo"
    WRONG = "wrong"


class MaterialStatus(StrEnum):
    PENDING = "pending"
    GENERATING = "generating"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True)
class ExerciseConfig:
    tier2_days: int = 7
    tier3_days: int = 14


@dataclass(frozen=True)
class Availability:
    distractors: bool
    listening: bool
    gap: bool


@dataclass(frozen=True)
class GapCheck:
    result: GapResult
    suggested: Rating


@dataclass(frozen=True)
class Segment:
    text: str | None
    blank: int | None


# --- Degrau e escolha do exercício (RN-001 a RN-003) ---


def tier(reps: int, stability: float | None, config: ExerciseConfig) -> int:
    if reps == 0 or stability is None or stability < config.tier2_days:
        return 1
    return 2 if stability < config.tier3_days else 3


def desired_exercise(tier: int, last: ExerciseType | None) -> ExerciseType:
    if tier == 1:
        return ExerciseType.MULTIPLE_CHOICE
    if tier == 3:
        return ExerciseType.GAP
    return ExerciseType.RECOGNITION if last == ExerciseType.LISTENING else ExerciseType.LISTENING


def choose_exercise(
    tier: int, last: ExerciseType | None, availability: Availability
) -> ExerciseType:
    desired = desired_exercise(tier, last)
    available = {
        ExerciseType.MULTIPLE_CHOICE: availability.distractors,
        ExerciseType.LISTENING: availability.listening,
        ExerciseType.GAP: availability.gap,
        ExerciseType.RECOGNITION: True,
    }[desired]
    return desired if available else ExerciseType.RECOGNITION


def in_steps(reps: int, phase: Phase) -> bool:
    return reps == 0 or phase in (Phase.LEARNING, Phase.RELEARNING)


# --- Múltipla escolha (RN-004, RN-007) ---


def short_translation(translation: str) -> str:
    """Primeira alternativa da tradução, sem parênteses ("cansado(a), exausto(a)" → "cansado").

    A opção certa com várias alternativas ou com marcas como "(a)" se entregava pelo formato.
    O prompt pede vírgula, mas a IA às vezes separa com barra.
    """
    # Parênteses saem antes do corte: podem ter vírgula ou barra dentro.
    plain = collapse_ws(re.sub(r"\([^()]*\)", "", translation))
    first = re.split(r"[,;/]", plain, maxsplit=1)[0].strip()
    return first or translation.strip()


def correct_option(senses: Sequence[SenseContent], highlighted: int | None) -> str:
    index = highlighted if highlighted is not None and 0 <= highlighted < len(senses) else 0
    return short_translation(senses[index].translation_pt)


def shuffled_options(correct: str, distractors: Sequence[str], seed: str) -> tuple[list[str], int]:
    options = [correct, *distractors]
    random.Random(seed).shuffle(options)  # noqa: S311 - embaralhar é determinístico por semente
    return options, options.index(correct)


def length_gives_away(correct: str, distractors: Sequence[str]) -> bool:
    """A certa se destaca pelo tamanho quando menos de duas erradas têm tamanho parecido."""
    tolerance = max(OPTION_LENGTH_SLACK, round(len(correct) * OPTION_LENGTH_RATIO))
    return sum(abs(len(d) - len(correct)) <= tolerance for d in distractors) < 2


def suggest_choice(is_correct: bool, steps: bool) -> Rating:
    if not is_correct:
        return Rating.AGAIN
    return Rating.GOOD if steps else Rating.HARD


# --- Correção da lacuna (RN-008, RN-014) ---


def normalize_answer(text: str, language: Language) -> str:
    t = unify_quotes(nfc(text)).casefold()
    t = "".join(" " if unicodedata.category(c).startswith("P") else c for c in t)
    t = collapse_ws(t).strip()
    return t.replace(" ", "") if language == Language.KO else t


def typo_units(text: str, language: Language) -> str:
    return unicodedata.normalize("NFD", text) if language == Language.KO else text


def osa_distance(a: str, b: str) -> int:
    """Distância de Damerau-Levenshtein restrita (inserção, remoção, troca, transposição)."""
    rows = len(a) + 1
    cols = len(b) + 1
    d = [[0] * cols for _ in range(rows)]
    for i in range(rows):
        d[i][0] = i
    for j in range(cols):
        d[0][j] = j
    for i in range(1, rows):
        for j in range(1, cols):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


def _is_typo(exp: Sequence[str], ans: Sequence[str], language: Language) -> bool:
    if len(exp) != len(ans):
        return False
    joined = "".join(exp)
    if language == Language.KO:
        if sum(1 for c in joined if "가" <= c <= "힣") < TYPO_MIN_SYLLABLES_KO:
            return False
    elif sum(1 for c in joined if c.isalpha()) < TYPO_MIN_LETTERS:
        return False
    total = sum(
        osa_distance(typo_units(e, language), typo_units(a, language))
        for e, a in zip(exp, ans, strict=True)
    )
    return total <= 1


def check_gap(
    expected: Sequence[str],
    others: Collection[str],
    answer: Sequence[str],
    *,
    hint_used: bool,
    steps: bool,
    language: Language,
) -> GapCheck:
    exp = [normalize_answer(p, language) for p in expected]
    ans = [normalize_answer(p, language) for p in answer]
    if ans == exp:
        result, rating = GapResult.CORRECT, (Rating.HARD if hint_used else Rating.GOOD)
    elif normalize_answer(" ".join(a for a in ans if a), language) in {
        normalize_answer(o, language) for o in others
    }:
        result, rating = GapResult.CLOSE_FORM, Rating.HARD
    elif _is_typo(exp, ans, language):
        result, rating = GapResult.CLOSE_TYPO, Rating.HARD
    else:
        result, rating = GapResult.WRONG, Rating.AGAIN
    if steps and rating == Rating.HARD:
        rating = Rating.GOOD
    return GapCheck(result, rating)


# --- Dica e segmentos (RF-009, RF-010) ---


def hint_mask(part: str, language: Language) -> str:
    """Primeira letra (ou sílaba) visível, o resto `_`; espaços e pontuação mantidos.

    NFC antes, para uma sílaba coreana em jamo (NFD) contar como uma só.
    """
    out: list[str] = []
    shown = False
    for c in nfc(part):
        if c.isspace() or (shown and not c.isalnum()):
            out.append(c)
        elif not shown:
            out.append(c)
            shown = True
        else:
            out.append("_")
    return "".join(out)


def gap_segments(text: str, parts: Sequence[tuple[int, int]]) -> list[Segment]:
    segments: list[Segment] = []
    cursor = 0
    for index, (start, end) in enumerate(parts):
        if start > cursor:
            segments.append(Segment(text[cursor:start], None))
        segments.append(Segment(None, index))
        cursor = end
    if cursor < len(text):
        segments.append(Segment(text[cursor:], None))
    return segments


def expected_display(text: str, parts: Sequence[tuple[int, int]]) -> list[str]:
    return [text[start:end] for start, end in parts]
