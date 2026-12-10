"""Exceções dos casos de uso da prática (as de validação vêm de `domain.practice`)."""

import uuid

from app.domain.practice import RecordingUnsupported

__all__ = [
    "EvaluationUnavailable",
    "PracticeAttemptNotFound",
    "PracticeRequestInvalid",
    "PracticeRoundNotFound",
    "PracticeTermsUnavailable",
    "RecordingNotFound",
    "RecordingTooLarge",
    "RecordingUnsupported",
]


class PracticeRequestInvalid(Exception):
    """Envio sem exatamente um entre `round_id` e `term_ids`, ou termos fora de 1..4 distintos."""


class PracticeRoundNotFound(Exception):
    """Rodada inexistente ou de outro usuário (indistinguíveis de propósito)."""


class PracticeAttemptNotFound(Exception):
    """Tentativa inexistente ou de outro usuário."""


class RecordingNotFound(Exception):
    pass


class PracticeTermsUnavailable(Exception):
    """Termos que deixaram de ser elegíveis entre o sorteio e o envio."""

    def __init__(self, term_ids: list[uuid.UUID]) -> None:
        super().__init__(term_ids)
        self.term_ids = term_ids


class EvaluationUnavailable(Exception):
    """A IA falhou ou respondeu fora do schema depois das chamadas permitidas (RN-010)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class RecordingTooLarge(Exception):
    def __init__(self, max_bytes: int) -> None:
        super().__init__(max_bytes)
        self.max_bytes = max_bytes
