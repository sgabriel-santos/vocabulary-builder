"""Exceções dos casos de uso da revisão."""


class CardNotFound(Exception):
    """Cartão inexistente, de outro usuário ou de termo excluído (indistinguíveis de propósito)."""


class CardStale(Exception):
    """O cartão mudou desde que foi apresentado (outra nota, desfazer ou suspensão)."""


class ReviewNotFound(Exception):
    pass


class UndoUnavailable(Exception):
    """A nota não é mais a última do cartão, ou o cartão mudou depois dela."""
