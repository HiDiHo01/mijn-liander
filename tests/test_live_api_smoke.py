"""Offline regression tests for the manually dispatched live smoke test."""

import runpy
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest


@pytest.fixture
def live_script() -> dict[str, object]:
    """Load the script without running its CLI entry point."""
    path = Path(__file__).parents[1] / ".github/scripts/liander_live_test.py"
    return runpy.run_path(str(path))


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ([{"aansluitingen": {"elektra": [{}], "gas": []}}], True),
        ([{"aansluitingen": {"elektra": [{}]}}], True),
        ([{"aansluitingen": {"gas": [{}]}}], True),
        ([], False),
        (None, False),
        ([{}], False),
        ([{"aansluitingen": {}}], False),
        ([{"aansluitingen": {"elektra": [None]}}], False),
        ([{"aansluitingen": {"elektra": None}}], False),
    ],
)
def test_response_validation(
    live_script: dict[str, object], payload: object, expected: bool
) -> None:
    """Reject malformed responses without requiring a gas connection."""
    assert live_script["_validate_connections"](payload) is expected


def test_missing_credentials(
    live_script: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Fail safely without contacting the API when a credential is missing."""
    monkeypatch.setenv("LIANDER_USERNAME", "private@example.invalid")
    monkeypatch.delenv("LIANDER_PASSWORD", raising=False)
    logger = MagicMock()
    monkeypatch.setitem(live_script["main"].__globals__, "logging", logger)
    assert live_script["main"]() == 1
    assert "private@example.invalid" not in capsys.readouterr().out


async def test_live_error_is_sanitized(
    live_script: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Prevent raw API errors and credentials from reaching CI output."""
    coordinator = MagicMock()
    coordinator._async_update_data = AsyncMock(
        side_effect=RuntimeError("private-payload")
    )
    coordinator_type = MagicMock()
    coordinator_type.__new__ = MagicMock(return_value=coordinator)
    monkeypatch.setitem(
        live_script["_run_live_test"].__globals__,
        "LianderDataUpdateCoordinator",
        coordinator_type,
    )
    assert await live_script["_run_live_test"]("private-user", "private-password") == 1
    captured = capsys.readouterr()
    assert captured.out == "Live test failed during authentication and initial account read.\n"
    assert not captured.err
