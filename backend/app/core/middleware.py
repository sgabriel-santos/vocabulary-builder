"""Middleware de contexto de request: request_id e log de acesso.

Nunca loga headers (Cookie/Set-Cookie) nem corpo de requests.
"""

import re
import time
import uuid
from collections.abc import Awaitable, Callable

import structlog
from fastapi import FastAPI, Request, Response

from app.core.monitoring import UNMATCHED_PATH, report_server_error

REQUEST_ID_HEADER = "X-Request-ID"
# Só id opaco: o valor vai aos logs e ao Sentry, e um cliente poderia mandar qualquer texto.
_REQUEST_ID = re.compile(r"[0-9a-f]{32}|[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)

logger = structlog.get_logger("app.http")


def _route_path(request: Request) -> str | None:
    """Template da rota (ex.: /api/v1/items/{id}) para não explodir a cardinalidade dos logs.

    Só depois do roteamento, que grava a rota no scope.
    """
    # Em rota de router incluído, `route.path` não tem o prefixo; o contexto do FastAPI tem.
    context = request.scope.get("fastapi", {}).get("effective_route_context")
    path = getattr(context or request.scope.get("route"), "path", None)
    return path if isinstance(path, str) else None


def add_request_context_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        received = request.headers.get(REQUEST_ID_HEADER, "")
        request_id = received if _REQUEST_ID.fullmatch(received) else uuid.uuid4().hex
        structlog.contextvars.bind_contextvars(request_id=request_id)
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers[REQUEST_ID_HEADER] = request_id
            if status >= 500:
                report_server_error(request.method, _route_path(request) or UNMATCHED_PATH, status)
            return response
        finally:
            route = _route_path(request)
            logger.info(
                "http_request",
                method=request.method,
                path=route or request.url.path,
                unmatched=route is None,
                status=status,
                duration_ms=round((time.perf_counter() - start) * 1000, 1),
            )
            structlog.contextvars.unbind_contextvars("request_id")
