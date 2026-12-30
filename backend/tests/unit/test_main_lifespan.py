"""A API abre o banco com os limites de tempo (F-27)."""

from typing import Any

import pytest
import structlog
from pydantic import SecretStr
from structlog.testing import capture_logs

from app import main
from app.adapters.db.engine import POOL_TIMEOUT_SECONDS, build_engine
from app.core.config import Settings


async def test_api_engine_has_request_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []

    def _build_engine(settings: Settings, **options: Any) -> Any:
        calls.append(options)
        return build_engine(settings, **options)

    monkeypatch.setattr(main, "build_engine", _build_engine)
    app = main.create_app(Settings(app_env="test", sentry_dsn=None))

    async with main.lifespan(app):
        assert calls == [{"request_limits": True}]
        assert app.state.engine.pool.timeout() == POOL_TIMEOUT_SECONDS


@pytest.mark.parametrize(("client_id", "disabled"), [("id", False), (None, True)])
async def test_api_logs_when_google_login_is_disabled(
    monkeypatch: pytest.MonkeyPatch, client_id: str | None, disabled: bool
) -> None:
    app = main.create_app(
        Settings(
            app_env="test",
            sentry_dsn=None,
            google_client_id=client_id,
            google_client_secret=SecretStr("secret"),
        )
    )

    # `create_app` guarda o logger em cache; um novo respeita o `capture_logs`.
    monkeypatch.setattr(main, "logger", structlog.get_logger())
    with capture_logs() as logs:
        async with main.lifespan(app):
            pass

    assert ("google_login_disabled" in [log["event"] for log in logs]) is disabled
