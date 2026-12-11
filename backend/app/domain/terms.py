"""Regras puras de termos e ocorrências: normalização, validação e lote. Sem I/O."""

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import parse_qs, urlsplit

TERM_MAX = 200
CONTEXT_MAX = 1000
URL_MAX = 2048
NOTES_MAX = 2000
BATCH_MAX_LINES = 1000


class TermStatus(StrEnum):
    PENDING = "pending"
    ENRICHING = "enriching"
    READY = "ready"
    FAILED = "failed"
    UNRECOGNIZED = "unrecognized"


class TermOrigin(StrEnum):
    MANUAL = "manual"
    BULK_IMPORT = "bulk_import"
    FREQUENCY_LIST = "frequency_list"
    VIDEO_EXTRACTION = "video_extraction"
    JOURNAL = "journal"


class TermType(StrEnum):
    WORD = "word"
    PHRASAL_VERB = "phrasal_verb"
    IDIOM = "idiom"
    COLLOCATION = "collocation"
    SLANG = "slang"
    ACRONYM = "acronym"
    OTHER = "other"


class TermErrorCode(StrEnum):
    TERM_REQUIRED = "term_required"
    TERM_NO_ALNUM = "term_no_alnum"
    TOO_LONG = "too_long"
    INVALID_URL = "invalid_url"
    INVALID_TIMESTAMP = "invalid_timestamp"
    NOTES_OVERFLOW = "notes_overflow"
    BATCH_TOO_LARGE = "batch_too_large"
    NO_VALID_LINES = "no_valid_lines"


# Não pode ser frozen: o Python (ex.: contextlib) atribui __traceback__ à exceção.
@dataclass(eq=False)
class TermValidationError(Exception):
    code: TermErrorCode
    field: str | None = None
    max: int | None = None

    def __post_init__(self) -> None:
        # O __init__ gerado pelo dataclass não preenche `args` (usado em str() e nos logs).
        super().__init__(self.code, self.field, self.max)


# --- Normalização (RN-001, RN-003) ---

_WS = re.compile(r"\s+")
_QUOTES = str.maketrans({"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"'})


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def collapse_ws(s: str) -> str:
    return _WS.sub(" ", nfc(s).strip())


def unify_quotes(s: str) -> str:
    return s.translate(_QUOTES)


def display_text(raw: str) -> str:
    return collapse_ws(raw)


def _is_edge_char(c: str) -> bool:
    return c.isspace() or unicodedata.category(c).startswith("P")


def normalize_term(raw: str) -> str:
    s = unify_quotes(collapse_ws(nfc(raw)).lower())
    start, end = 0, len(s)
    while start < end and _is_edge_char(s[start]):
        start += 1
    while end > start and _is_edge_char(s[end - 1]):
        end -= 1
    s = s[start:end]
    if s.startswith("to ") and s[3:].strip():
        s = s[3:].strip()
    return s


def validate_term_text(raw: str | None, field: str = "term") -> tuple[str, str, str]:
    """Devolve (original, exibido, normalizado)."""
    stripped = nfc(raw or "").strip()
    if not stripped:
        raise TermValidationError(TermErrorCode.TERM_REQUIRED, field)
    if len(stripped) > TERM_MAX:
        raise TermValidationError(TermErrorCode.TOO_LONG, field, TERM_MAX)
    normalized = normalize_term(stripped)
    if not any(c.isalnum() for c in normalized):
        raise TermValidationError(TermErrorCode.TERM_NO_ALNUM, field)
    return stripped, display_text(stripped), normalized


# --- Timestamp (RN-011) ---

_TS_PATTERNS = (
    re.compile(r"^(\d{1,6})$", re.ASCII),
    re.compile(r"^(\d{1,4}):(\d{1,2})$", re.ASCII),
    re.compile(r"^(\d{1,3}):(\d{1,2}):(\d{1,2})$", re.ASCII),
)
_YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
_YT_T = re.compile(r"^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?$", re.ASCII)


def parse_timestamp(raw: str | None) -> int | None:
    s = (raw or "").strip()
    if not s:
        return None
    match = next((m for p in _TS_PATTERNS if (m := p.match(s))), None)
    if match is None:
        raise TermValidationError(TermErrorCode.INVALID_TIMESTAMP, "source_timestamp")
    parts = [int(g) for g in match.groups()]
    if any(p > 59 for p in parts[1:]):
        raise TermValidationError(TermErrorCode.INVALID_TIMESTAMP, "source_timestamp")
    seconds = 0
    for part in parts:
        seconds = seconds * 60 + part
    return seconds


def timestamp_from_youtube_url(url: str | None) -> int | None:
    if not url:
        return None
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
    except ValueError:
        return None
    if host not in _YT_HOSTS:
        return None
    t = parse_qs(parsed.query).get("t", [""])[0]
    match = _YT_T.match(t)
    if not t or match is None or not any(match.groups()):
        return None
    h, m, s = (int(g or 0) for g in match.groups())
    return h * 3600 + m * 60 + s


def resolve_timestamp(explicit_raw: str | None, url: str | None) -> int | None:
    explicit = parse_timestamp(explicit_raw)
    return explicit if explicit is not None else timestamp_from_youtube_url(url)


# --- URL e campos opcionais ---


def clean_optional(raw: str | None) -> str | None:
    s = (raw or "").strip()
    return s or None


def validate_url(raw: str | None) -> str | None:
    s = clean_optional(raw)
    if s is None:
        return None
    if len(s) > URL_MAX:
        raise TermValidationError(TermErrorCode.TOO_LONG, "source_url", URL_MAX)
    try:
        parsed = urlsplit(s)
    except ValueError as e:
        raise TermValidationError(TermErrorCode.INVALID_URL, "source_url") from e
    if (
        parsed.scheme.lower() not in {"http", "https"}
        or not parsed.netloc
        or any(c.isspace() for c in s)
    ):
        raise TermValidationError(TermErrorCode.INVALID_URL, "source_url")
    return s


def validate_batch_source_url(raw: str | None) -> str | None:
    """Fonte comum ao lote (RN-013): guarda o vídeo, sem o minuto do `t` do YouTube."""
    url = validate_url(raw)
    if url is None:
        return None
    parsed = urlsplit(url)
    if parsed.hostname not in _YT_HOSTS or not parsed.query:
        return url
    # Remove só os pares `t=`, preservando o restante da query como foi colado.
    kept = [p for p in parsed.query.split("&") if p.split("=", 1)[0] != "t"]
    return parsed._replace(query="&".join(kept)).geturl()


def validate_optional_text(raw: str | None, field: str, max_len: int) -> str | None:
    s = clean_optional(nfc(raw) if raw else raw)
    if s is not None and len(s) > max_len:
        raise TermValidationError(TermErrorCode.TOO_LONG, field, max_len)
    return s


# --- Captura validada e notas (RN-005, RN-006) ---


@dataclass(frozen=True)
class OccurrenceFields:
    context_sentence: str | None
    source_url: str | None
    source_timestamp_seconds: int | None


@dataclass(frozen=True)
class ValidatedCapture:
    original_text: str
    display_text: str
    normalized_text: str
    context_sentence: str | None
    source_url: str | None
    source_timestamp_seconds: int | None
    notes: str | None


def validate_occurrence_fields(
    context_sentence: str | None, source_url: str | None, source_timestamp: str | None
) -> OccurrenceFields:
    ctx = validate_optional_text(context_sentence, "context_sentence", CONTEXT_MAX)
    url = validate_url(source_url)
    ts = resolve_timestamp(source_timestamp, url)
    return OccurrenceFields(ctx, url, ts)


def validate_capture(
    term: str | None,
    context_sentence: str | None = None,
    source_url: str | None = None,
    source_timestamp: str | None = None,
    notes: str | None = None,
) -> ValidatedCapture:
    original, display, normalized = validate_term_text(term)
    occ = validate_occurrence_fields(context_sentence, source_url, source_timestamp)
    cleaned_notes = validate_optional_text(notes, "notes", NOTES_MAX)
    return ValidatedCapture(
        original_text=original,
        display_text=display,
        normalized_text=normalized,
        context_sentence=occ.context_sentence,
        source_url=occ.source_url,
        source_timestamp_seconds=occ.source_timestamp_seconds,
        notes=cleaned_notes,
    )


def append_notes(current: str | None, new: str | None) -> str | None:
    if not new:
        return current
    combined = new if not current else f"{current}\n\n{new}"
    if len(combined) > NOTES_MAX:
        raise TermValidationError(TermErrorCode.NOTES_OVERFLOW, "notes", NOTES_MAX)
    return combined


# --- Lote (RN-007, RF-006) ---


class LineStatus(StrEnum):
    NEW = "new"
    EXISTING = "existing"
    INVALID = "invalid"


@dataclass(frozen=True)
class BulkLine:
    line_number: int  # 1-based, contando também as linhas em branco
    term: str
    context_sentence: str | None
    capture: ValidatedCapture | None
    error: TermValidationError | None


@dataclass(frozen=True)
class ClassifiedLine:
    line: BulkLine
    status: LineStatus
    duplicate_in_batch: bool


def parse_bulk_text(text: str) -> list[BulkLine]:
    non_blank = [(i + 1, line) for i, line in enumerate(text.splitlines()) if line.strip()]
    if len(non_blank) > BATCH_MAX_LINES:
        raise TermValidationError(TermErrorCode.BATCH_TOO_LARGE, "text", BATCH_MAX_LINES)
    out: list[BulkLine] = []
    for number, line in non_blank:
        term_part, _, sentence_part = line.partition("|")
        term, sentence = term_part.strip(), sentence_part.strip() or None
        try:
            capture = validate_capture(term, context_sentence=sentence)
        except TermValidationError as e:
            out.append(BulkLine(number, term, sentence, None, e))
        else:
            out.append(BulkLine(number, term, sentence, capture, None))
    return out


def classify_batch(lines: list[BulkLine], existing_normalized: set[str]) -> list[ClassifiedLine]:
    seen: set[str] = set()
    result: list[ClassifiedLine] = []
    for line in lines:
        if line.capture is None:
            result.append(ClassifiedLine(line, LineStatus.INVALID, False))
            continue
        normalized = line.capture.normalized_text
        if normalized in seen:
            result.append(ClassifiedLine(line, LineStatus.EXISTING, True))
        elif normalized in existing_normalized:
            result.append(ClassifiedLine(line, LineStatus.EXISTING, False))
        else:
            result.append(ClassifiedLine(line, LineStatus.NEW, False))
            seen.add(normalized)
    return result
