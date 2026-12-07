"""Exceções dos casos de uso do áudio."""


class AudioNotFound(Exception):
    """Inexistente, de outro usuário, ainda não pronto ou sem arquivo (RN-009)."""


class AudioNotFailed(Exception):
    """ "Gerar áudio de novo" só vale para áudio que falhou (RF-004)."""
