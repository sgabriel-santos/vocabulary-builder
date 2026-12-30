"""Exceções dos casos de uso de contas e limites (CLI)."""


class AccountNotFound(Exception):
    pass


class InvalidCostLimit(ValueError):
    def __init__(self, maximum: object) -> None:
        super().__init__(f"Use um valor de 0 a {maximum}, com até 2 casas (ex.: 0.20)")


class InviteInvalid(Exception):
    """Vencido, esgotado, cancelado ou inexistente: quem abre o link não sabe qual (RN-004)."""


class EmailTaken(Exception):
    """Já existe conta com o e-mail (ou com a identidade do Google); o convite não é gasto."""


class InviteNotFound(Exception):
    """Id inexistente, na CLI."""
