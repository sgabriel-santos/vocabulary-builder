"""Exceções dos casos de uso do enriquecimento (as de validação vêm de `domain.enrichment`)."""

from decimal import Decimal

from app.domain.ai_limits import AiBlock


class NoEnrichment(Exception):
    """O termo ainda não tem enriquecimento para editar ou receber frases."""


class TermProcessing(Exception):
    """O termo já está na fila ou sendo processado."""


class AiBlocked(Exception):
    """Pedido de IA recusado; `spent` e `limit` são os da pessoa, no dia."""

    def __init__(self, block: AiBlock, spent: Decimal, limit: Decimal) -> None:
        super().__init__(block, spent, limit)
        self.block = block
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
