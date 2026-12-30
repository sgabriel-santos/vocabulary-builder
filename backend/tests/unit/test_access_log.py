import logging

import pytest

from app.core.config import Settings
from app.core.logging import configure_logging


@pytest.mark.parametrize(
    ("path", "logged"),
    [
        ("/api/v1/auth/google/callback?state=s&code=secret", "/api/v1/auth/google/callback"),
        ("/api/v1/terms?page=2", "/api/v1/terms?page=2"),
    ],
)
def test_access_log_hides_what_google_returns(
    test_settings: Settings, caplog: pytest.LogCaptureFixture, path: str, logged: str
) -> None:
    configure_logging(test_settings)

    with caplog.at_level(logging.INFO, logger="uvicorn.access"):
        # O mesmo formato do uvicorn.
        logging.getLogger("uvicorn.access").info(
            '%s - "%s %s HTTP/%s" %d', "1.2.3.4:5", "GET", path, "1.1", 303
        )

    assert caplog.messages == [f'1.2.3.4:5 - "GET {logged} HTTP/1.1" 303']
