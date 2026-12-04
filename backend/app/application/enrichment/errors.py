"""Exceções dos casos de uso do enriquecimento (as de validação vêm de `domain.enrichment`)."""

from decimal import Decimal


class NoEnrichment(Exception):
    """O termo ainda não tem enriquecimento para editar ou receber frases."""


class TermProcessing(Exception):
    """O termo já está na fila ou sendo processado."""


class DailyLimitReached(Exception):
    def __init__(self, spent: Decimal, limit: Decimal) -> None:
        super().__init__(spent, limit)
        self.spent = spent
        self.limit = limit


class MergeStale(Exception):
    """A proposta de fusão mudou desde que o cliente a exibiu (RF-010)."""


class NoMergeProposal(Exception):
    pass


class SentenceNotFound(Exception):
    pass


class SentenceNotEditable(Exception):
    """Só frases próprias podem ser editadas (RF-008)."""
