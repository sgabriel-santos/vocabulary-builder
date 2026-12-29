"""Envio de erros, tempos e logs ao Sentry (ADR 0025). Sem DSN, nada é iniciado.

Tudo o que sai é reconstruído a partir de listas do que é permitido: um campo novo, do SDK
ou dos logs, não chega ao Sentry até entrar numa delas.
"""

import sys
import uuid
from contextlib import suppress
from typing import TYPE_CHECKING, Any, Literal

import sentry_sdk
import structlog
from sentry_sdk import logger as sentry_logger
from sentry_sdk.integrations.atexit import AtexitIntegration
from sentry_sdk.integrations.dedupe import DedupeIntegration
from sentry_sdk.integrations.excepthook import ExcepthookIntegration
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
from sentry_sdk.integrations.starlette import StarletteIntegration

from app.core.config import Settings

if TYPE_CHECKING:
    from sentry_sdk.integrations import Integration
    from sentry_sdk.transport import Transport

Service = Literal["api", "worker"]

HEALTH_PATH = "/api/v1/health"
_SERVER_ERROR = "server_error_response"
UNMATCHED_PATH = "unmatched"

_LOG_FIELDS = frozenset(
    {
        "level",
        "request_id",
        "method",
        "path",
        "status",
        "duration_ms",
        "server_ms",
        "latency_ms",
        "error_code",
        "error_type",
        "kind",
        "outcome",
        "reason",
        "attempts",
        "service",
        "model",
    }
)
# Metadados que o próprio SDK anexa a logs e spans.
_SDK_ATTRIBUTES = frozenset(
    {
        "sentry.environment",
        "sentry.release",
        "sentry.sdk.name",
        "sentry.sdk.version",
        "sentry.op",
        "sentry.origin",
        "sentry.segment.id",
        "sentry.segment.name",
        "sentry.segment.name.source",
        "sentry.trace.parent_span_id",
        "user.id",
    }
)
_SPAN_ATTRIBUTES = _SDK_ATTRIBUTES | {
    "http.request.method",
    "http.response.status_code",
    "http.route",
    "db.system.name",
    "db.driver.name",
    "db.query.text",
}
_EVENT_KEYS = (
    "event_id",
    "timestamp",
    "level",
    "platform",
    "release",
    "environment",
    "sdk",
    "fingerprint",
)
_TRACE_KEYS = (
    "trace_id",
    "span_id",
    "parent_span_id",
    "op",
    "status",
    "origin",
    "dynamic_sampling_context",
)
_FRAME_KEYS = (
    "filename",
    "abs_path",
    "module",
    "function",
    "lineno",
    "in_app",
    "pre_context",
    "context_line",
    "post_context",
)
_TAG_KEYS = ("log_event", "method", "path", "status")


def configure_monitoring(
    settings: Settings, *, service: Service, transport: Transport | None = None
) -> None:
    if settings.sentry_dsn is None:
        return

    # Só as integrações listadas: as automáticas incluem a do Gemini, que envia prompts.
    integrations: list[Integration] = [
        AtexitIntegration(),
        DedupeIntegration(),
        ExcepthookIntegration(),
    ]
    if service == "api":
        integrations += [
            # As respostas 5xx são relatadas por `report_server_error`.
            StarletteIntegration(failed_request_status_codes=set()),
            FastApiIntegration(failed_request_status_codes=set()),
            SqlalchemyIntegration(),
        ]

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_env,
        release=settings.sentry_release,
        transport=transport,
        default_integrations=False,
        auto_enabling_integrations=False,
        integrations=integrations,
        traces_sampler=_sample_rate if service == "api" else None,
        trace_propagation_targets=[],
        enable_db_query_source=False,
        auto_session_tracking=False,
        attach_stacktrace=False,
        max_breadcrumbs=0,
        max_request_body_size="never",
        data_collection={
            "user_info": False,
            "cookies": {"mode": "off"},
            "http_headers": {"request": {"mode": "off"}},
            "http_bodies": [],
            "url_query_params": {"mode": "off"},
            "gen_ai": {"inputs": False, "outputs": False},
            "database_query_data": False,
            "stack_frame_variables": False,
        },
        before_send=lambda event, _: _clean_event(event, service),
        before_send_log=lambda log, _: _clean_log(log, service),
        before_send_span=lambda span, _: _clean_span(span, service),
        before_send_metric=lambda *_: None,
        before_breadcrumb=lambda *_: None,
    )


def set_monitoring_user(user_id: uuid.UUID) -> None:
    """Identifica a conta só pelo id interno, no escopo da requisição."""
    scope = sentry_sdk.get_isolation_scope()
    scope.set_user({"id": str(user_id)})
    scope.set_attribute("user.id", str(user_id))


def report_server_error(method: str, path: str, status: int) -> None:
    """Resposta 5xx devolvida sem exceção não tratada (ex.: avaliação indisponível)."""
    if path == HEALTH_PATH:  # a falha do banco já é relatada pelo log da rota
        return
    with sentry_sdk.new_scope() as scope:
        scope.fingerprint = [_SERVER_ERROR, method, path, str(status)]
        scope.set_tag("method", method)
        scope.set_tag("path", path)
        scope.set_tag("status", status)
        sentry_sdk.capture_message(_SERVER_ERROR, level="error")


def forward_log(
    _: Any, __: str, event_dict: structlog.typing.EventDict
) -> structlog.typing.EventDict:
    """Processador do structlog: envia o log e transforma o que tem exceção em erro."""
    with suppress(Exception):  # o monitoramento nunca quebra quem está registrando
        if sentry_sdk.get_client().is_active():
            _send_log(event_dict)
    return event_dict


def _send_log(event_dict: structlog.typing.EventDict) -> None:
    event = str(event_dict.get("event"))
    if event == "http_request" and event_dict.get("path") == HEALTH_PATH:
        return

    attributes = {
        key: value[:200] if isinstance(value, str) else value
        for key, value in event_dict.items()
        if key in _LOG_FIELDS and isinstance(value, (str, int, float))
    }
    if event_dict.get("unmatched"):  # o endereço pedido fica só no log local
        attributes["path"] = UNMATCHED_PATH
    level = event_dict.get("level")
    send = {
        "warning": sentry_logger.warning,
        "error": sentry_logger.error,
        "critical": sentry_logger.fatal,
        "info": sentry_logger.info,
    }.get(str(level))
    if send is None:  # abaixo de INFO
        return
    send(event, attributes=attributes)

    exc_info = event_dict.get("exc_info")
    if exc_info:
        with sentry_sdk.new_scope() as scope:
            scope.set_tag("log_event", event)
            sentry_sdk.capture_exception(sys.exc_info() if exc_info is True else exc_info)


def _sample_rate(context: dict[str, Any]) -> float:
    path = (context.get("asgi_scope") or {}).get("path")
    return 0.0 if path == HEALTH_PATH else 1.0


def _pick(source: Any, keys: tuple[str, ...]) -> dict[str, Any]:
    return {key: source[key] for key in keys if key in source}


def _clean_event(event: Any, service: Service) -> Any:
    clean = _pick(event, _EVENT_KEYS)
    clean["tags"] = _pick(event.get("tags") or {}, _TAG_KEYS) | {"service": service}

    if event.get("message") == _SERVER_ERROR:
        clean["message"] = _SERVER_ERROR
    if (event.get("transaction_info") or {}).get("source") == "route":
        clean["transaction"] = event.get("transaction")
        clean["transaction_info"] = {"source": "route"}
    if method := (event.get("request") or {}).get("method"):
        clean["request"] = {"method": method}
    if user_id := (event.get("user") or {}).get("id"):
        clean["user"] = {"id": user_id}
    if trace := (event.get("contexts") or {}).get("trace"):
        clean["contexts"] = {"trace": _pick(trace, _TRACE_KEYS)}
    if exceptions := (event.get("exception") or {}).get("values"):
        clean["exception"] = {"values": [_clean_exception(e) for e in exceptions]}
    return clean


def _clean_exception(exception: Any) -> dict[str, Any]:
    # Sem a mensagem: a de qualquer exceção pode repetir o que o usuário enviou.
    clean = _pick(exception, ("type", "module"))
    if mechanism := exception.get("mechanism"):
        clean["mechanism"] = _pick(mechanism, ("type", "handled"))
    if frames := (exception.get("stacktrace") or {}).get("frames"):
        clean["stacktrace"] = {"frames": [_pick(frame, _FRAME_KEYS) for frame in frames]}
    return clean


def _clean_log(log: Any, service: Service) -> Any:
    allowed = _SDK_ATTRIBUTES | _LOG_FIELDS
    log["attributes"] = {k: v for k, v in log["attributes"].items() if k in allowed}
    log["attributes"]["service"] = service
    return log


def _clean_span(span: Any, service: Service) -> Any:
    # Se este callback levantar, o SDK envia o span original: na falha, sai um span vazio.
    try:
        attributes = {
            k: v for k, v in (span.get("attributes") or {}).items() if k in _SPAN_ATTRIBUTES
        }
        attributes["service"] = service
        op = str(attributes.get("sentry.op", "span"))
        if op == "db":
            name = str(attributes.get("db.query.text", op))
        elif op.endswith(".server"):
            # Sem rota reconhecida, o nome seria o endereço pedido.
            name = str(attributes.get("http.route", UNMATCHED_PATH))
            if "http.route" not in attributes:
                attributes["sentry.segment.name"] = name
        else:
            name = op
        span["name"] = name
        span["attributes"] = attributes
    except Exception:
        span = {"name": "span", "attributes": {}}
    return span
