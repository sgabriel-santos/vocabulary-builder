"""Exceções dos casos de uso de autenticação."""


class InvalidCredentials(Exception):
    """E-mail inexistente ou senha incorreta (indistinguíveis de propósito)."""


class AccountSuspended(Exception):
    """Só é levantada depois de a senha conferir (RN-012)."""


class GoogleFlowExpired(Exception):
    """Sem identidade do Google confirmada: vencida, já usada ou inexistente."""


class GoogleUnavailable(Exception):
    """Login do Google sem as credenciais configuradas."""


class UserAlreadyExists(Exception):
    pass
