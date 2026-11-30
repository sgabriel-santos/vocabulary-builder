"""Exceções dos casos de uso de termos (as de validação vêm de `domain.terms`)."""

from app.application.terms.dto import TermRef


class TermNotFound(Exception):
    """Termo inexistente ou de outro usuário (indistinguíveis de propósito)."""


class OccurrenceNotFound(Exception):
    pass


class TermConflict(Exception):
    def __init__(self, existing: TermRef) -> None:
        super().__init__(existing)
        self.existing = existing
