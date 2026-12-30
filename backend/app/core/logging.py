"""Logging estruturado com structlog (console em dev, JSON em produção)."""

import logging

import structlog

from app.core.config import Settings
from app.core.monitoring import forward_log

_GOOGLE_CALLBACK = "/api/v1/auth/google/callback"


def _hide_google_code(record: logging.LogRecord) -> bool:
    """O log de acesso do uvicorn traz o endereço inteiro, com o código do Google."""
    if isinstance(record.args, tuple):
        record.args = tuple(
            _GOOGLE_CALLBACK
            if isinstance(arg, str) and arg.startswith(f"{_GOOGLE_CALLBACK}?")
            else arg
            for arg in record.args
        )
    return True


def configure_logging(settings: Settings) -> None:
    level = logging.getLevelNamesMapping().get(settings.log_level.upper(), logging.INFO)
    renderer: structlog.typing.Processor = (
        structlog.processors.JSONRenderer()
        if settings.log_format == "json"
        else structlog.dev.ConsoleRenderer()
    )
    logging.getLogger("uvicorn.access").addFilter(_hide_google_code)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            forward_log,
            structlog.processors.format_exc_info
            if settings.log_format == "json"
            else structlog.processors.StackInfoRenderer(),
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        cache_logger_on_first_use=True,
    )
