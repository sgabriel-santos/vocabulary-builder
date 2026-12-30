"""Regras puras de autenticação: sem I/O, sem framework."""

import hashlib
from datetime import datetime, timedelta

# Intervalo mínimo entre renovações da expiração deslizante (evita um UPDATE por request).
SESSION_RENEW_INTERVAL = timedelta(hours=1)

EMAIL_MAX = 320
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 1024


class InvalidUserInput(ValueError):
    """E-mail ou senha fora das regras mínimas de cadastro."""


class InvalidEmail(InvalidUserInput):
    pass


class InvalidPassword(InvalidUserInput):
    pass


def normalize_email(email: str) -> str:
    return email.strip().lower()


def is_valid_email(email: str) -> bool:
    local, sep, domain = email.partition("@")
    if not (sep and local and domain) or "@" in domain or len(email) > EMAIL_MAX:
        return False
    # Espaço no meio é erro de digitação, e o Postgres recusa o NUL com erro 500.
    return " " not in email and email.isprintable()


def parse_email(email: str) -> str:
    """O e-mail normalizado; levanta `InvalidEmail` se o formato não servir."""
    email = normalize_email(email)
    if not is_valid_email(email):
        raise InvalidEmail("E-mail inválido")
    return email


def check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise InvalidPassword(f"A senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise InvalidPassword(f"A senha pode ter no máximo {MAX_PASSWORD_LENGTH} caracteres")


def hash_token(token: str) -> str:
    """SHA-256 (hex) do token: o banco nunca guarda o token em texto puro."""
    return hashlib.sha256(token.encode()).hexdigest()


def session_expires_at(now: datetime, ttl: timedelta) -> datetime:
    return now + ttl


def is_session_expired(expires_at: datetime, now: datetime) -> bool:
    return expires_at <= now


def should_renew_session(last_seen_at: datetime, now: datetime) -> bool:
    return now - last_seen_at > SESSION_RENEW_INTERVAL
