"""Sentry na API: nada além do permitido sai no envelope (blueprint F-27 §3.4).

Os marcadores ficam em constantes, longe das linhas que levantam erro: o código-fonte em
volta de cada quadro da pilha é enviado.
"""

import json
import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx
import pytest
import pytest_asyncio
import sentry_sdk
import structlog
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from google import genai
from google.genai import types
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel
from sentry_sdk.envelope import Envelope
from sentry_sdk.transport import Transport
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.engine import build_sessionmaker
from app.adapters.db.models import ProviderCallLog, User
from app.adapters.llm.gemini import GeminiProvider
from app.api.deps import CurrentUser, DbSession, suggestion_llm_provider
from app.core.config import Settings
from app.core.container import (
    get_clock,
    get_db_session,
    get_password_hasher,
    get_session_factory,
)
from app.core.monitoring import configure_monitoring
from app.main import create_app
from app.ports.llm import LLMConfigError
from tests.api.conftest import API_ORIGIN, USER_EMAIL, USER_PASSWORD
from tests.factories import single_session_factory
from tests.fakes.clock import FakeClock
from tests.fakes.llm import FakeLLMProvider
from tests.fakes.password_hasher import FakePasswordHasher

DSN = "https://public@sentry.invalid/1"
SECRETS = {
    "email": "secret-marker@example.com",
    "term": "zzmarkerterm",
    "sentence": "zzmarker sentence about the sea",
    "cookie": "zzmarkercookie",
    "search": "zzmarkersearch",
    "header": "zzmarkerheader",
    "prompt": "zzmarkerprompt",
    "answer": "zzmarkeranswer",
}
JOINED = " | ".join(SECRETS.values())


class FakeTransport(Transport):
    def __init__(self) -> None:
        super().__init__()
        self.envelopes: list[Envelope] = []

    def capture_envelope(self, envelope: Envelope) -> None:
        self.envelopes.append(envelope)

    def raw(self) -> str:
        sentry_sdk.flush()
        return b"".join(e.serialize() for e in self.envelopes).decode()

    def items(self, kind: str) -> list[dict[str, Any]]:
        sentry_sdk.flush()
        found: list[dict[str, Any]] = []
        for envelope in self.envelopes:
            for item in envelope.items:
                if item.type == kind:
                    payload = json.loads(item.payload.get_bytes())
                    found += payload.get("items", [payload])
        return found


class Payload(BaseModel):
    count: int


def _add_routes(app: FastAPI) -> None:
    @app.post("/api/v1/boom/{item_id}", tags=["test"])
    async def boom(item_id: str, user: CurrentUser) -> None:
        structlog.get_logger("test").info(
            "with_extra_field", error_message=JOINED, key=JOINED, reason="expired"
        )
        local_value = JOINED
        raise RuntimeError(local_value)

    @app.get("/api/v1/sql-boom", tags=["test"])
    async def sql_boom(db: DbSession) -> None:
        await db.execute(text("SELECT CAST(:value AS integer)"), {"value": JOINED})

    @app.get("/api/v1/validation-boom", tags=["test"])
    async def validation_boom() -> None:
        Payload.model_validate({"count": JOINED})

    @app.get("/api/v1/logged-boom", tags=["test"])
    async def logged_boom() -> None:
        try:
            raise KeyError(JOINED)
        except KeyError:
            structlog.get_logger("test").exception("handled_failure", error=JOINED)

    @app.get("/api/v1/unavailable", tags=["test"])
    async def unavailable() -> JSONResponse:
        return JSONResponse({"detail": JOINED}, 503)


@pytest.fixture
def transport() -> Iterator[FakeTransport]:
    transport = FakeTransport()
    yield transport
    sentry_sdk.get_client().close()
    sentry_sdk.get_global_scope().set_client(None)


def _settings(test_settings: Settings, **update: Any) -> Settings:
    return test_settings.model_copy(update={"sentry_dsn": DSN, **update})


@pytest.fixture
def app(
    test_settings: Settings,
    transport: FakeTransport,
    engine: Any,
    db_session: Any,
    fake_clock: FakeClock,
) -> FastAPI:
    settings = _settings(test_settings, sentry_release="abc123")
    configure_monitoring(settings, service="api", transport=transport)
    # `create_app` com DSN trocaria o transporte falso pelo real.
    app = create_app(test_settings)
    _add_routes(app)

    async def _db_session() -> AsyncIterator[Any]:
        yield db_session

    app.dependency_overrides[get_db_session] = _db_session
    app.dependency_overrides[get_password_hasher] = FakePasswordHasher
    app.dependency_overrides[get_clock] = lambda: fake_clock
    app.state.sessionmaker = build_sessionmaker(engine)
    return app


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url=API_ORIGIN,
        headers={"Origin": API_ORIGIN},
    ) as client:
        yield client


async def _login(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/login", json={"email": USER_EMAIL, "password": USER_PASSWORD}
    )
    assert response.status_code == 204


def _assert_no_secret(raw: str) -> None:
    for name, marker in SECRETS.items():
        assert marker not in raw, f"{name} vazou"
    for marker in (USER_EMAIL, USER_PASSWORD, "vocab_session"):
        assert marker not in raw


def _exception_types(transport: FakeTransport) -> set[str]:
    return {
        value["type"]
        for event in transport.items("event")
        for value in event.get("exception", {}).get("values", [])
    }


async def test_unhandled_error_sends_type_stack_route_and_account_id(
    client: AsyncClient, transport: FakeTransport, user: User
) -> None:
    await _login(client)
    client.cookies.set("other", SECRETS["cookie"])

    response = await client.post(
        f"/api/v1/boom/42?q={SECRETS['search']}",
        json={"term": SECRETS["term"], "sentence": SECRETS["sentence"]},
        headers={"X-Custom": SECRETS["header"]},
    )

    assert response.status_code == 500
    [event] = transport.items("event")
    assert event["transaction"] == "/api/v1/boom/{item_id}"
    assert event["user"] == {"id": str(user.id)}
    assert event["tags"] == {"service": "api"}
    assert event["release"] == "abc123"
    [exception] = event["exception"]["values"]
    assert exception["type"] == "RuntimeError"
    assert "value" not in exception
    assert exception["stacktrace"]["frames"]
    assert all("vars" not in frame for frame in exception["stacktrace"]["frames"])

    server = [s for s in transport.items("span") if s["name"] == "/api/v1/boom/{item_id}"]
    assert server[0]["attributes"]["user.id"]["value"] == str(user.id)
    assert server[0]["attributes"]["service"]["value"] == "api"
    [access] = [
        log
        for log in transport.items("log")
        if log["body"] == "http_request" and log["attributes"]["status"]["value"] == 500
    ]
    assert access["attributes"]["path"]["value"] == "/api/v1/boom/{item_id}"
    [log] = [log for log in transport.items("log") if log["body"] == "with_extra_field"]
    assert log["attributes"]["reason"]["value"] == "expired"
    assert log["attributes"]["user.id"]["value"] == str(user.id)
    assert not {"error_message", "key"} & set(log["attributes"])
    _assert_no_secret(transport.raw())


async def test_request_is_linked_to_its_sql_without_values(
    client: AsyncClient, transport: FakeTransport, user: User
) -> None:
    await _login(client)

    response = await client.get(f"/api/v1/terms?q={SECRETS['search']}")

    assert response.status_code == 200
    spans = transport.items("span")
    [server] = [s for s in spans if s["name"] == "/api/v1/terms"]
    queries = [
        s
        for s in spans
        if s["trace_id"] == server["trace_id"] and s["name"].lstrip().startswith("SELECT")
    ]
    assert queries
    _assert_no_secret(transport.raw())


@pytest.mark.parametrize(
    ("path", "error"),
    [
        ("/api/v1/sql-boom", "DataError"),
        ("/api/v1/validation-boom", "ValidationError"),
        ("/api/v1/logged-boom", "KeyError"),
    ],
)
async def test_error_messages_never_leave(
    client: AsyncClient, transport: FakeTransport, path: str, error: str
) -> None:
    await client.get(path)

    assert error in _exception_types(transport)
    _assert_no_secret(transport.raw())


async def test_returned_5xx_is_reported(client: AsyncClient, transport: FakeTransport) -> None:
    response = await client.get("/api/v1/unavailable")

    assert response.status_code == 503
    [event] = transport.items("event")
    assert event["message"] == "server_error_response"
    assert event["tags"] == {
        "service": "api",
        "method": "GET",
        "path": "/api/v1/unavailable",
        "status": 503,
    }
    _assert_no_secret(transport.raw())


@pytest.mark.parametrize("prefix", ["/nowhere", "/api/v1/nowhere", "/api/v1/terms/42/x"])
async def test_unknown_address_is_never_sent(
    client: AsyncClient, transport: FakeTransport, prefix: str
) -> None:
    response = await client.get(f"{prefix}/{SECRETS['term']}?q={SECRETS['search']}")

    assert response.status_code == 404
    assert "unmatched" in {s["name"] for s in transport.items("span")}
    [access] = [log for log in transport.items("log") if log["body"] == "http_request"]
    assert access["attributes"]["path"]["value"] == "unmatched"
    _assert_no_secret(transport.raw())


async def test_health_is_not_measured(client: AsyncClient, transport: FakeTransport) -> None:
    response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert transport.items("span") == []
    assert transport.items("log") == []


@pytest.mark.parametrize(
    ("path", "template"),
    [
        ("/api/v1/auth/me", "/api/v1/auth/me"),
        (f"/api/v1/terms/{uuid.uuid4()}", "/api/v1/terms/{term_id}"),
    ],
)
async def test_access_log_has_the_route_of_included_routers(
    client: AsyncClient, transport: FakeTransport, path: str, template: str
) -> None:
    await client.get(path)

    [access] = [log for log in transport.items("log") if log["body"] == "http_request"]
    assert access["attributes"]["path"]["value"] == template


async def test_request_id_from_the_client_is_kept_only_if_opaque(
    client: AsyncClient, transport: FakeTransport
) -> None:
    received = str(uuid.uuid4())

    kept = await client.get("/api/v1/auth/me", headers={"X-Request-ID": received})
    replaced = await client.get("/api/v1/auth/me", headers={"X-Request-ID": SECRETS["term"]})

    assert kept.headers["X-Request-ID"] == received
    assert replaced.headers["X-Request-ID"] != SECRETS["term"]
    assert received in transport.raw()
    _assert_no_secret(transport.raw())


async def test_unhealthy_database_is_reported_once_per_check(
    app: FastAPI, client: AsyncClient, transport: FakeTransport
) -> None:
    class _BrokenSession:
        async def execute(self, *_: Any) -> None:
            raise ConnectionError(JOINED)

    app.dependency_overrides[get_db_session] = _BrokenSession

    response = await client.get("/api/v1/health")

    assert response.status_code == 503
    [event] = transport.items("event")
    assert event["tags"] == {"service": "api", "log_event": "health_database_unavailable"}
    _assert_no_secret(transport.raw())


async def test_gemini_call_sends_no_prompt_nor_answer(
    transport: FakeTransport, test_settings: Settings
) -> None:
    configure_monitoring(_settings(test_settings), service="api", transport=transport)

    def _reply(_: httpx.Request) -> httpx.Response:
        content = {"role": "model", "parts": [{"text": SECRETS["answer"]}]}
        return httpx.Response(200, json={"candidates": [{"content": content}]})

    client = genai.Client(
        api_key="key",
        http_options=types.HttpOptions(
            httpx_async_client=httpx.AsyncClient(transport=httpx.MockTransport(_reply))
        ),
    )
    provider = GeminiProvider(
        api_key=None, model="m", timeout_seconds=1, temperature=0, client=client
    )

    with sentry_sdk.start_span(name="request"):
        result = await provider.generate_json(
            system=SECRETS["prompt"], user=SECRETS["term"], json_schema={}, history=[]
        )

    assert result.text == SECRETS["answer"]
    assert "google_genai" not in sentry_sdk.get_client().integrations
    _assert_no_secret(transport.raw())


async def test_suggestion_text_never_leaves(
    app: FastAPI,
    client: AsyncClient,
    transport: FakeTransport,
    db_session: AsyncSession,
    user: User,
) -> None:
    llm = FakeLLMProvider([LLMConfigError("bad_request", f"refused: {SECRETS['sentence']}")])
    app.dependency_overrides[suggestion_llm_provider] = lambda: llm
    app.dependency_overrides[get_session_factory] = lambda: single_session_factory(db_session)
    await _login(client)

    with structlog.testing.capture_logs() as logs:
        response = await client.post(
            "/api/v1/terms/suggestions",
            json={"language": "en", "text": SECRETS["sentence"]},
        )

    assert response.status_code == 503
    assert SECRETS["sentence"] in llm.calls[0].user
    assert SECRETS["sentence"] not in str(logs)
    log = (await db_session.scalars(select(ProviderCallLog))).one()
    assert (log.error_code, log.error_message) == ("bad_request", None)
    _assert_no_secret(transport.raw())


def test_worker_sends_errors_and_logs_without_spans(
    transport: FakeTransport, test_settings: Settings
) -> None:
    configure_monitoring(_settings(test_settings), service="worker", transport=transport)

    with sentry_sdk.start_span(name="loop"):
        try:
            raise ValueError(JOINED)
        except ValueError:
            structlog.get_logger("test").exception("worker_iteration_failed")

    [event] = transport.items("event")
    assert event["tags"] == {"service": "worker", "log_event": "worker_iteration_failed"}
    [log] = transport.items("log")
    assert log["attributes"]["service"]["value"] == "worker"
    assert transport.items("span") == []
    _assert_no_secret(transport.raw())


def test_without_dsn_the_sdk_is_not_started(test_settings: Settings) -> None:
    configure_monitoring(test_settings, service="api")

    assert not sentry_sdk.get_client().is_active()


async def test_failure_to_send_does_not_break_the_request(
    transport: FakeTransport, test_settings: Settings
) -> None:
    # Transporte real apontado para uma porta fechada.
    app = create_app(_settings(test_settings, sentry_dsn="http://public@127.0.0.1:1/1"))
    _add_routes(app)

    async with AsyncClient(transport=ASGITransport(app=app), base_url=API_ORIGIN) as client:
        response = await client.get("/api/v1/logged-boom")
        sentry_sdk.flush(timeout=1)

    assert response.status_code == 200
