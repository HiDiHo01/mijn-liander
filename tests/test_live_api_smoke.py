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
    class FakeCoordinator:
        """Simulate a coordinator whose production request fails."""

        _async_update_data = AsyncMock(side_effect=RuntimeError("private-payload"))
    monkeypatch.setitem(
        live_script["_run_live_test"].__globals__,
        "LianderDataUpdateCoordinator",
        FakeCoordinator,
    )
    assert await live_script["_run_live_test"]("private-user", "private-password", False) == 1
    captured = capsys.readouterr()
    assert captured.out == "Live test failed during authentication and initial account read.\n"
    assert not captured.err


@pytest.mark.parametrize(
    ("accounts", "expect_gas", "valid"),
    [
        ([{"elektra": [{"contract": True}], "gas": []}], False, True),
        ([{"elektra": [{"contract": True}], "gas": [{"contract": False}]}], False, True),
        ([{"elektra": [{"contract": True}], "gas": [{"contract": True}]}], True, True),
        ([{"elektra": [{"contract": True}], "gas": [{"contract": True}]}], False, False),
        ([{"elektra": [{"contract": True}], "gas": []}], True, False),
        ([{"elektra": [{"contract": False}], "gas": []}], False, False),
        ([{"elektra": [{}], "gas": []}], False, False),
        ([{"elektra": [{"contract": True}]}], False, False),
        ([{"elektra": [{"contract": True}], "gas": [{}]}], False, False),
        ([{"elektra": [{"contract": True}], "gas": [{"contract": None}]}], False, False),
        ([{"elektra": [{"contract": True}], "gas": [{"contract": 0}]}], False, False),
        ([{"elektra": [{"contract": True}], "gas": [{"contract": "false"}]}], False, False),
        ([{"elektra": [{"contract": True}], "gas": [None]}], False, False),
        ([{"gas": [{"contract": True}]}], True, False),
        (
            [{"elektra": [{"contract": True}], "gas": []}, {"gas": [{"contract": True}]}],
            True,
            True,
        ),
        (
            [{"elektra": [{"contract": True}], "gas": []}, {"elektra": []}],
            False,
            False,
        ),
    ],
)
def test_account_expectations(
    live_script: dict[str, object],
    accounts: list[dict[str, object]],
    expect_gas: bool,
    valid: bool,
) -> None:
    """Check account-wide contract expectations without assuming missing gas is absent."""
    payload = [{"aansluitingen": account} for account in accounts]
    assert (live_script["_validate_account"](payload, expect_gas) is None) is valid


@pytest.mark.parametrize("expectation", ["true", "false", "", "invalid"])
def test_shared_environment_configuration(
    live_script: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
    expectation: str,
) -> None:
    """Read standardized credentials and reject an invalid gas expectation."""
    monkeypatch.setenv("LIANDER_USERNAME", "synthetic-user")
    monkeypatch.setenv("LIANDER_PASSWORD", "synthetic-password")
    monkeypatch.setenv("LIANDER_EXPECT_GAS", expectation)
    globals_dict = live_script["main"].__globals__
    runner = AsyncMock(return_value=0)
    monkeypatch.setitem(globals_dict, "_run_live_test", runner)
    monkeypatch.setitem(globals_dict, "logging", MagicMock())
    if expectation in ("true", "false"):
        assert live_script["main"]() == 0
        runner.assert_awaited_once_with(
            "synthetic-user", "synthetic-password", expectation == "true"
        )
    else:
        assert live_script["main"]() == 1
        runner.assert_not_awaited()


@pytest.mark.parametrize("second_has_gas", [True, False])
async def test_contract_expectation_after_renewal(
    live_script: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    second_has_gas: bool,
) -> None:
    """Check both reads and fail when the second read changes the gas expectation."""
    def _payload(has_gas: bool) -> list[dict[str, object]]:
        """Build a synthetic response with the selected gas state."""
        return [
            {
                "aansluitingen": {
                    "elektra": [{"contract": True, "ean": "private-ean"}],
                    "gas": [{"contract": has_gas}],
                }
            }
        ]

    class FakeCoordinator:
        """Return synthetic responses for the initial and renewed requests."""

        _async_update_data = AsyncMock(
            side_effect=[_payload(True), _payload(second_has_gas)]
        )

    monkeypatch.setitem(
        live_script["_run_live_test"].__globals__,
        "LianderDataUpdateCoordinator",
        FakeCoordinator,
    )
    result = await live_script["_run_live_test"]("synthetic-user", "synthetic-password", True)
    assert result == (0 if second_has_gas else 1)
    assert FakeCoordinator._async_update_data.await_count == 2
    output = capsys.readouterr().out
    assert "private-ean" not in output
    if not second_has_gas:
        assert "token renewal and second account read" in output
