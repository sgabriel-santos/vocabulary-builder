"""Exceções dos casos de uso de contas e limites (CLI)."""


class AccountNotFound(Exception):
    pass


class InvalidCostLimit(ValueError):
    def __init__(self, maximum: object) -> None:
        super().__init__(f"Use um valor de 0 a {maximum}, com até 2 casas (ex.: 0.20)")
