import contextlib
from collections.abc import Iterator

import pytest

from app.domain.terms import (
    BATCH_MAX_LINES,
    CONTEXT_MAX,
    NOTES_MAX,
    TERM_MAX,
    URL_MAX,
    LineStatus,
    TermErrorCode,
    TermValidationError,
    append_notes,
    classify_batch,
    display_text,
    normalize_term,
    parse_bulk_text,
    parse_timestamp,
    resolve_timestamp,
    timestamp_from_youtube_url,
    validate_batch_source_url,
    validate_capture,
    validate_optional_text,
    validate_term_text,
    validate_url,
)

# --- normalização (RN-001) e texto exibido (RN-003) ---


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  give up", "give up"),
        ("Give Up", "give up"),
        ("give    up", "give up"),
        ("give\tup\n", "give up"),
        ("  Give   Up! ", "give up"),
        ('"break a leg"', "break a leg"),
        ("\u201cbreak a leg\u201d", "break a leg"),
        ("¿qué?", "qué"),
        ("to give up", "give up"),
        ("To  Give Up", "give up"),
        ("to", "to"),
        ("to   ", "to"),
        ("today", "today"),
        ("don\u2019t", "don't"),
        ("don\u2018t", "don't"),
        ("say \u201chi\u201d now", 'say "hi" now'),
        ("well-known", "well-known"),
        ("Mr. Smith", "mr. smith"),
        ("!!!", ""),
        ("gave up", "gave up"),
    ],
)
def test_normalize_term(raw: str, expected: str) -> None:
    assert normalize_term(raw) == expected


def test_normalize_term_does_not_lemmatize() -> None:
    assert normalize_term("gave up") != normalize_term("give up")


def test_display_text_strips_and_collapses_only() -> None:
    assert display_text("  Give   Up! ") == "Give Up!"


# --- validação do termo (RN-002) ---


def test_validate_term_text_returns_original_display_and_normalized() -> None:
    assert validate_term_text("  Give   Up! ") == ("Give   Up!", "Give Up!", "give up")


@pytest.mark.parametrize("raw", [None, "", "   ", "\n\t"])
def test_validate_term_text_requires_term(raw: str | None) -> None:
    with pytest.raises(TermValidationError) as exc:
        validate_term_text(raw)
    assert exc.value.code is TermErrorCode.TERM_REQUIRED
    assert exc.value.field == "term"


@pytest.mark.parametrize("raw", ["!!!", "$", "...", "\u201c\u201d"])
def test_validate_term_text_requires_alnum(raw: str) -> None:
    with pytest.raises(TermValidationError) as exc:
        validate_term_text(raw)
    assert exc.value.code is TermErrorCode.TERM_NO_ALNUM


def test_validate_term_text_accepts_max_length() -> None:
    validate_term_text("a" * TERM_MAX)


def test_validate_term_text_rejects_over_max_length() -> None:
    with pytest.raises(TermValidationError) as exc:
        validate_term_text("  " + "a" * (TERM_MAX + 1) + "  ")
    assert (exc.value.code, exc.value.field, exc.value.max) == (
        TermErrorCode.TOO_LONG,
        "term",
        TERM_MAX,
    )


def test_validate_term_text_uses_given_field() -> None:
    with pytest.raises(TermValidationError) as exc:
        validate_term_text("", field="text")
    assert exc.value.field == "text"


def test_validation_error_survives_context_manager_reraise() -> None:
    @contextlib.contextmanager
    def passthrough() -> Iterator[None]:
        yield

    with pytest.raises(TermValidationError), passthrough():
        validate_term_text("")


def test_validation_error_has_readable_args() -> None:
    err = TermValidationError(TermErrorCode.TOO_LONG, "term", TERM_MAX)
    assert err.args == (TermErrorCode.TOO_LONG, "term", TERM_MAX)


# --- timestamp (RN-011) ---


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, None),
        ("", None),
        ("   ", None),
        ("0", 0),
        ("222", 222),
        (" 222 ", 222),
        ("3:42", 222),
        ("75:30", 4530),
        ("0:59", 59),
        ("1:02:05", 3725),
        ("1:00:00", 3600),
    ],
)
def test_parse_timestamp_valid(raw: str | None, expected: int | None) -> None:
    assert parse_timestamp(raw) == expected


@pytest.mark.parametrize(
    "raw", ["1:75", "1:60", "1:60:00", "1:00:60", "abc", ":30", "1:", "1::2", "-5", "1.5", "٣"]
)
def test_parse_timestamp_invalid(raw: str) -> None:
    with pytest.raises(TermValidationError) as exc:
        parse_timestamp(raw)
    assert exc.value.code is TermErrorCode.INVALID_TIMESTAMP
    assert exc.value.field == "source_timestamp"


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.youtube.com/watch?v=x&t=222", 222),
        ("https://www.youtube.com/watch?v=x&t=222s", 222),
        ("https://youtu.be/x?t=3m42s", 222),
        ("https://m.youtube.com/watch?v=x&t=1h2m3s", 3723),
        ("https://youtube.com/watch?v=x&t=2h", 7200),
        ("https://WWW.YOUTUBE.COM/watch?v=x&t=10", 10),
        ("https://www.youtube.com/watch?v=x", None),
        ("https://www.youtube.com/watch?v=x&t=", None),
        ("https://www.youtube.com/watch?v=x&t=abc", None),
        ("https://www.youtube.com/watch?v=x&t=s", None),
        ("https://vimeo.com/123?t=222", None),
        ("https://notyoutube.com/watch?t=222", None),
        ("http://[abc", None),
        (None, None),
        ("", None),
    ],
)
def test_timestamp_from_youtube_url(url: str | None, expected: int | None) -> None:
    assert timestamp_from_youtube_url(url) == expected


def test_resolve_timestamp_explicit_wins_over_url() -> None:
    assert resolve_timestamp("10", "https://youtu.be/x?t=222") == 10


def test_resolve_timestamp_falls_back_to_url() -> None:
    assert resolve_timestamp(None, "https://youtu.be/x?t=222") == 222
    assert resolve_timestamp("  ", "https://youtu.be/x?t=222") == 222


def test_resolve_timestamp_invalid_explicit_is_error_even_with_url() -> None:
    with pytest.raises(TermValidationError):
        resolve_timestamp("abc", "https://youtu.be/x?t=222")


# --- URL e opcionais ---


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, None),
        ("   ", None),
        ("https://example.com", "https://example.com"),
        ("  http://example.com/a?b=c  ", "http://example.com/a?b=c"),
        ("HTTPS://example.com", "HTTPS://example.com"),
    ],
)
def test_validate_url_valid(raw: str | None, expected: str | None) -> None:
    assert validate_url(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "ftp://example.com",
        "example.com",
        "https://",
        "http:///path",
        "https://exa mple.com",
        "http://[abc",
    ],
)
def test_validate_url_invalid(raw: str) -> None:
    with pytest.raises(TermValidationError) as exc:
        validate_url(raw)
    assert exc.value.code is TermErrorCode.INVALID_URL
    assert exc.value.field == "source_url"


def test_validate_url_length_limit() -> None:
    base = "https://example.com/"
    validate_url(base + "a" * (URL_MAX - len(base)))
    with pytest.raises(TermValidationError) as exc:
        validate_url(base + "a" * (URL_MAX - len(base) + 1))
    assert (exc.value.code, exc.value.max) == (TermErrorCode.TOO_LONG, URL_MAX)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, None),
        ("   ", None),
        ("https://example.com/post?t=10", "https://example.com/post?t=10"),
        ("https://www.youtube.com/watch?v=abc", "https://www.youtube.com/watch?v=abc"),
        ("https://www.youtube.com/watch?v=abc&t=754s", "https://www.youtube.com/watch?v=abc"),
        ("https://youtu.be/abc?t=754", "https://youtu.be/abc"),
        ("https://youtu.be/abc?si=x%20y&t=3m&list=L", "https://youtu.be/abc?si=x%20y&list=L"),
        ("https://m.youtube.com/watch?tt=1&v=abc", "https://m.youtube.com/watch?tt=1&v=abc"),
    ],
)
def test_validate_batch_source_url_drops_youtube_timestamp(
    raw: str | None, expected: str | None
) -> None:
    assert validate_batch_source_url(raw) == expected


def test_validate_batch_source_url_invalid() -> None:
    with pytest.raises(TermValidationError) as exc:
        validate_batch_source_url("youtube.com/watch?v=abc")
    assert (exc.value.code, exc.value.field) == (TermErrorCode.INVALID_URL, "source_url")


def test_validate_optional_text() -> None:
    assert validate_optional_text("  ", "notes", 5) is None
    assert validate_optional_text(" abc ", "notes", 5) == "abc"
    with pytest.raises(TermValidationError) as exc:
        validate_optional_text("abcdef", "notes", 5)
    assert (exc.value.code, exc.value.field, exc.value.max) == (TermErrorCode.TOO_LONG, "notes", 5)


# --- captura validada (RN-005) ---


def test_validate_capture_all_fields() -> None:
    capture = validate_capture(
        "  Give  Up! ",
        context_sentence="  I won't give up.  ",
        source_url="https://youtu.be/x?t=3m42s",
        source_timestamp=None,
        notes="  desistir ",
    )
    assert capture.original_text == "Give  Up!"
    assert capture.display_text == "Give Up!"
    assert capture.normalized_text == "give up"
    assert capture.context_sentence == "I won't give up."
    assert capture.source_url == "https://youtu.be/x?t=3m42s"
    assert capture.source_timestamp_seconds == 222
    assert capture.notes == "desistir"


def test_validate_capture_empty_optionals_become_none() -> None:
    capture = validate_capture(
        "word", context_sentence=" ", source_url="", source_timestamp=" ", notes=""
    )
    assert capture.context_sentence is None
    assert capture.source_url is None
    assert capture.source_timestamp_seconds is None
    assert capture.notes is None


def test_validate_capture_reports_first_error_in_field_order() -> None:
    with pytest.raises(TermValidationError) as exc:
        validate_capture("word", context_sentence="x" * (CONTEXT_MAX + 1), source_url="ftp://x")
    assert exc.value.field == "context_sentence"

    with pytest.raises(TermValidationError) as exc:
        validate_capture("word", source_url="ftp://x", source_timestamp="abc")
    assert exc.value.code is TermErrorCode.INVALID_URL


def test_validate_capture_notes_limit() -> None:
    with pytest.raises(TermValidationError) as exc:
        validate_capture("word", notes="x" * (NOTES_MAX + 1))
    assert (exc.value.code, exc.value.field) == (TermErrorCode.TOO_LONG, "notes")


# --- notas (RN-006) ---


def test_append_notes_without_current() -> None:
    assert append_notes(None, "new") == "new"


def test_append_notes_without_new() -> None:
    assert append_notes("current", None) == "current"
    assert append_notes(None, None) is None


def test_append_notes_joins_with_blank_line() -> None:
    assert append_notes("current", "new") == "current\n\nnew"


def test_append_notes_at_limit_is_ok() -> None:
    current = "x" * (NOTES_MAX - 3)
    assert append_notes(current, "y") == current + "\n\ny"


def test_append_notes_overflow() -> None:
    with pytest.raises(TermValidationError) as exc:
        append_notes("x" * (NOTES_MAX - 2), "y")
    assert (exc.value.code, exc.value.field, exc.value.max) == (
        TermErrorCode.NOTES_OVERFLOW,
        "notes",
        NOTES_MAX,
    )


# --- lote (RN-007, RF-006) ---


def test_parse_bulk_text_ignores_blank_lines_and_keeps_numbering() -> None:
    lines = parse_bulk_text("give up\n\n   \nbreak a leg | Good luck!\n")
    assert [(line.line_number, line.term) for line in lines] == [(1, "give up"), (4, "break a leg")]
    assert lines[1].context_sentence == "Good luck!"
    assert lines[1].capture is not None
    assert lines[1].capture.context_sentence == "Good luck!"


def test_parse_bulk_text_splits_on_first_pipe() -> None:
    [line] = parse_bulk_text("pipe | a | b | c")
    assert line.term == "pipe"
    assert line.context_sentence == "a | b | c"


def test_parse_bulk_text_empty_sentence_after_pipe_is_none() -> None:
    [line] = parse_bulk_text("give up |   ")
    assert line.context_sentence is None
    assert line.capture is not None
    assert line.capture.context_sentence is None


def test_parse_bulk_text_keeps_original_form() -> None:
    [line] = parse_bulk_text("  To Give Up! ")
    assert line.capture is not None
    assert line.capture.original_text == "To Give Up!"
    assert line.capture.normalized_text == "give up"


def test_parse_bulk_text_pipe_without_term_is_invalid() -> None:
    [line] = parse_bulk_text("| only a sentence")
    assert line.capture is None
    assert line.error is not None
    assert line.error.code is TermErrorCode.TERM_REQUIRED


def test_parse_bulk_text_long_sentence_is_invalid() -> None:
    [line] = parse_bulk_text("word | " + "x" * (CONTEXT_MAX + 1))
    assert line.capture is None
    assert line.error is not None
    assert (line.error.code, line.error.field) == (TermErrorCode.TOO_LONG, "context_sentence")


def test_parse_bulk_text_accepts_max_lines_with_blanks() -> None:
    text = "\n\n".join(f"term{i}" for i in range(BATCH_MAX_LINES))
    assert len(parse_bulk_text(text)) == BATCH_MAX_LINES


def test_parse_bulk_text_rejects_over_max_lines() -> None:
    text = "\n".join(f"term{i}" for i in range(BATCH_MAX_LINES + 1))
    with pytest.raises(TermValidationError) as exc:
        parse_bulk_text(text)
    assert (exc.value.code, exc.value.field, exc.value.max) == (
        TermErrorCode.BATCH_TOO_LARGE,
        "text",
        BATCH_MAX_LINES,
    )


def test_parse_bulk_text_empty() -> None:
    assert parse_bulk_text("  \n\n") == []


def test_classify_batch() -> None:
    lines = parse_bulk_text("new one\nexisting\nNew One!\n!!!\nto existing")
    result = classify_batch(lines, existing_normalized={"existing"})
    assert [(c.line.line_number, c.status, c.duplicate_in_batch) for c in result] == [
        (1, LineStatus.NEW, False),
        (2, LineStatus.EXISTING, False),
        (3, LineStatus.EXISTING, True),
        (4, LineStatus.INVALID, False),
        (5, LineStatus.EXISTING, False),
    ]


JAMO_SA = "사"
SYLLABLE_SA = "사"


def test_nfc_composes_hangul_jamo() -> None:
    from app.domain.terms import nfc

    assert nfc(JAMO_SA) == SYLLABLE_SA
    assert nfc("café") == "café"


def test_jamo_and_syllable_give_the_same_normalized_term() -> None:
    assert normalize_term(JAMO_SA) == normalize_term(SYLLABLE_SA) == SYLLABLE_SA
    assert validate_term_text(JAMO_SA) == validate_term_text(SYLLABLE_SA)


def test_decomposed_accents_are_normalized() -> None:
    assert normalize_term("café") == "café"


def test_optional_text_is_nfc() -> None:
    assert validate_optional_text(JAMO_SA, "notes", 10) == SYLLABLE_SA


def test_user_sentence_and_attempt_text_are_nfc() -> None:
    from app.domain.enrichment import validate_user_sentence
    from app.domain.practice import validate_attempt_text

    assert validate_user_sentence(JAMO_SA, None).text == SYLLABLE_SA
    assert validate_attempt_text(JAMO_SA) == SYLLABLE_SA
