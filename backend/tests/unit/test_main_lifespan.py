"""A API abre o banco com os limites de tempo (F-27)."""

from typing import Any

import pytest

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
