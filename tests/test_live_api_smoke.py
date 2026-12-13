"""Offline regression tests for the manually dispatched live smoke test."""

import json
import runpy
from copy import deepcopy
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
                    "elektra": [{"contract": True, "ean": "000000000000000001"}],
                    "gas": [{"contract": has_gas, "ean": "000000000000000002"}],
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
    assert "000000000000000001" not in output
    assert "000000000000000002" not in output
    assert output.count("PASS: Gas EAN format") == (2 if second_has_gas else 1)
    assert "PASS: Gas active contract" in output
    if not second_has_gas:
        assert "token renewal and second account read" in output


@pytest.fixture
def synthetic_account() -> list[dict[str, object]]:
    """Load a fresh synthetic electricity and gas account."""
    path = Path(__file__).parent / "fixtures/liander_account.json"
    return json.loads(path.read_text(encoding="utf-8"))


async def test_live_reads_use_separate_opaque_tokens(
    live_script: dict[str, object],
    synthetic_account: list[dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Run both real coordinator reads offline and check each uses its own login."""
    factory = MagicMock()
    session = MagicMock()
    factory.return_value.__aenter__.return_value = session
    tokens = ["first-test-token", "second-test-token"]
    login = MagicMock(status=200)
    login.json = AsyncMock(side_effect=[{"jwt": token} for token in tokens])
    account = MagicMock(status=200)
    account.json = AsyncMock(return_value=synthetic_account)
    session.post.return_value.__aenter__.return_value = login
    session.get.return_value.__aenter__.return_value = account
    monkeypatch.setattr("aiohttp.ClientSession", factory)

    assert await live_script["_run_live_test"]("synthetic", "synthetic-password", True) == 0
    assert session.post.call_count == session.get.call_count == 2
    assert [call.kwargs["headers"]["Authorization"] for call in session.get.call_args_list] == [
        f"Bearer {token}" for token in tokens
    ]
    output = capsys.readouterr().out
    assert not any(token in output for token in tokens)


def test_individual_gas_and_electricity_checks(
    live_script: dict[str, object],
    synthetic_account: list[dict[str, object]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Expose check outcomes, not meter or account values."""
    assert live_script["_report_read"](synthetic_account, True, "initial read")
    output = capsys.readouterr().out
    for label in (
        "Gas EAN format",
        "Gas meter list structure",
        "Gas meter number",
        "Gas meter type",
        "Gas register count",
        "Gas connection capacity",
        "Gas maximum capacity",
        "Gas network costs",
        "Gas active contract",
        "Electricity phase count",
        "Electricity maximum power",
    ):
        assert f"PASS: {label}" in output
    for private_value in (
        "000000000000000001",
        "000000000000000002",
        "TEST-GAS-001",
        "TEST-ELECTRIC-001",
        "Voorbeeldstraat",
        "250.00",
    ):
        assert private_value not in output


def test_electricity_only_skips_gas_checks(
    live_script: dict[str, object],
    synthetic_account: list[dict[str, object]],
) -> None:
    """Never claim gas field checks passed when no active gas exists."""
    synthetic_account[0]["aansluitingen"]["gas"] = []
    results = live_script["_field_results"](synthetic_account)
    assert results["Gas fields"] == "SKIP (no active contract)"
    assert not any(key.startswith("Gas ") and status == "PASS" for key, status in results.items())


def test_gas_only_field_validation(
    live_script: dict[str, object],
    synthetic_account: list[dict[str, object]],
) -> None:
    """Support gas-only payloads independently of the configured live accounts."""
    synthetic_account[0]["aansluitingen"]["elektra"] = []
    results = live_script["_field_results"](synthetic_account)
    assert results["Electricity fields"] == "SKIP (no active contract)"
    assert results["Gas EAN format"] == "PASS"


@pytest.mark.parametrize(
    ("field", "value", "label", "status"),
    [
        ("ean", None, "Gas EAN format", "FAIL"),
        ("ean", "invalid-ean", "Gas EAN format", "FAIL"),
        ("ean", "１２３４５６７８９０１２３４５６７８", "Gas EAN format", "FAIL"),
        ("ean", 123456789012345678, "Gas EAN format", "FAIL"),
        ("maximaleCapaciteit", "8,9", "Gas maximum capacity", "PASS"),
        ("maximaleCapaciteit", 0, "Gas maximum capacity", "PASS"),
        ("maximaleCapaciteit", -1, "Gas maximum capacity", "WARN"),
        ("maximaleCapaciteit", True, "Gas maximum capacity", "WARN"),
        ("maximaleCapaciteit", "NaN", "Gas maximum capacity", "WARN"),
        ("maximaleCapaciteit", None, "Gas maximum capacity", "SKIP"),
        ("netwerkkosten", "250,00", "Gas network costs", "PASS"),
        ("netwerkkosten", "Infinity", "Gas network costs", "WARN"),
        ("toestemmingVoorUitlezen", False, "Gas meter reading permission", "PASS"),
        ("toestemmingVoorUitlezen", 0, "Gas meter reading permission", "WARN"),
        ("aansluitwaarde", "", "Gas connection capacity", "WARN"),
    ],
)
def test_field_statuses(
    live_script: dict[str, object],
    synthetic_account: list[dict[str, object]],
    field: str,
    value: object,
    label: str,
    status: str,
) -> None:
    """Distinguish valid, missing, null and malformed field values."""
    synthetic_account[0]["aansluitingen"]["gas"][0][field] = value
    assert live_script["_field_results"](synthetic_account)[label].startswith(status)


def test_partial_meter_data_and_schema_drift(
    live_script: dict[str, object],
    synthetic_account: list[dict[str, object]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Check every active meter and keep unknown field names out of output."""
    gas = synthetic_account[0]["aansluitingen"]["gas"][0]
    gas["meters"].append({"type": "Gasmeter", "private-unknown-key": "private-value"})
    gas["private-connection-key"] = "private-value"
    results = live_script["_field_results"](synthetic_account)
    assert results["Gas meter number"] == "SKIP (missing)"
    assert results["Gas meter type"] == "PASS"
    assert results["Gas meter schema"].startswith("WARN")
    assert results["Gas connection schema"].startswith("WARN")
    assert live_script["_report_read"](synthetic_account, True, "initial read")
    assert "private-" not in capsys.readouterr().out


def test_multiple_addresses_and_missing_meter_lists(
    live_script: dict[str, object],
    synthetic_account: list[dict[str, object]],
) -> None:
    """Do not allow one good connection to mask missing fields on another."""
    synthetic_account.append(
        {"aansluitingen": {"gas": [{"contract": True, "ean": "000000000000000009"}]}}
    )
    results = live_script["_field_results"](synthetic_account)
    assert results["Gas EAN format"] == "PASS"
    assert results["Gas meter list structure"] == "SKIP (missing)"
    assert results["Gas meter number"] == "SKIP (missing)"
    del synthetic_account[1]["aansluitingen"]["gas"][0]["ean"]
    assert live_script["_field_results"](synthetic_account)["Gas EAN format"].startswith("FAIL")


@pytest.mark.parametrize("bad_second_read", [False, True])
async def test_required_field_failure_on_either_read(
    live_script: dict[str, object],
    synthetic_account: list[dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    bad_second_read: bool,
) -> None:
    """Fail the workflow if required field validation fails before or after renewal."""
    malformed = deepcopy(synthetic_account)
    malformed[0]["aansluitingen"]["gas"][0]["ean"] = "private-invalid-ean"
    responses = [synthetic_account, malformed] if bad_second_read else [malformed]

    class FakeCoordinator:
        """Return synthetic API results without network access."""

        _async_update_data = AsyncMock(side_effect=responses)

    monkeypatch.setitem(
        live_script["_run_live_test"].__globals__,
        "LianderDataUpdateCoordinator",
        FakeCoordinator,
    )
    assert await live_script["_run_live_test"]("synthetic-user", "synthetic-password", True) == 1
    assert FakeCoordinator._async_update_data.await_count == len(responses)
    output = capsys.readouterr().out
    assert "FAIL (required field missing, null or invalid): Gas EAN format" in output
    assert "private-invalid-ean" not in output


@pytest.mark.parametrize(
    ("field", "value", "label", "status"),
    [
        ("meternummer", 123, "Gas meter number", "WARN"),
        ("meternummer", "", "Gas meter number", "WARN"),
        ("type", None, "Gas meter type", "SKIP"),
        ("aantalTelwerken", 0, "Gas register count", "PASS"),
        ("aantalTelwerken", True, "Gas register count", "WARN"),
        ("aantalTelwerken", -1, "Gas register count", "WARN"),
        ("slimmeMeter", False, "Gas smart meter flag", "PASS"),
    ],
)
def test_gas_meter_field_statuses(
    live_script: dict[str, object],
    synthetic_account: list[dict[str, object]],
    field: str,
    value: object,
    label: str,
    status: str,
) -> None:
    """Validate gas meter metadata and explicit false or zero values."""
    synthetic_account[0]["aansluitingen"]["gas"][0]["meters"][0][field] = value
    assert live_script["_field_results"](synthetic_account)[label].startswith(status)


@pytest.mark.parametrize(
    ("phases", "status"),
    [(1, "PASS"), ("2", "PASS"), ("3", "PASS"), (0, "WARN"), (True, "WARN"), (None, "SKIP")],
)
def test_electricity_phase_count(
    live_script: dict[str, object],
    synthetic_account: list[dict[str, object]],
    phases: object,
    status: str,
) -> None:
    """Avoid assuming that all electricity meters have three phases."""
    synthetic_account[0]["aansluitingen"]["elektra"][0]["meters"][0]["aantalFasen"] = phases
    assert live_script["_field_results"](synthetic_account)["Electricity phase count"].startswith(status)


@pytest.mark.parametrize(
    ("meters", "status"),
    [(None, "SKIP"), ([], "PASS"), ([None], "WARN"), ({}, "WARN")],
)
def test_unavailable_meter_collections(
    live_script: dict[str, object],
    synthetic_account: list[dict[str, object]],
    meters: object,
    status: str,
) -> None:
    """Never claim meter fields pass when a collection is empty or unavailable."""
    synthetic_account[0]["aansluitingen"]["gas"][0]["meters"] = meters
    results = live_script["_field_results"](synthetic_account)
    assert results["Gas meter list structure"].startswith(status)
    assert results["Gas meter number"].startswith("SKIP")


def test_mixed_meter_records_are_not_discarded(
    live_script: dict[str, object],
    synthetic_account: list[dict[str, object]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A malformed sibling must not hide another meter's invalid fields."""
    gas = synthetic_account[0]["aansluitingen"]["gas"][0]
    gas["meters"] = [
        {"meternummer": 987654321, "type": "Gasmeter"},
        None,
        {"meternummer": "synthetic-meter", "private-schema-key": "private-value"},
    ]
    results = live_script["_field_results"](synthetic_account)
    assert results["Gas meter number"].startswith("WARN")
    assert "observed integer" in results["Gas meter number"]
    assert results["Gas meter list structure"].startswith("WARN")
    assert results["Gas meter count availability (derived)"].startswith("WARN")
    assert results["Gas meter schema"].startswith("WARN")
    assert live_script["_report_read"](synthetic_account, True, "initial read")
    output = capsys.readouterr().out
    for private_value in ("987654321", "synthetic-meter", "private-schema-key", "private-value"):
        assert private_value not in output


@pytest.mark.parametrize(
    ("value", "category"),
    [(False, "boolean"), (1, "integer"), (1.5, "number"), ([], "array"), ({}, "object")],
)
def test_safe_schema_type_categories(
    live_script: dict[str, object], value: object, category: str
) -> None:
    """Report only static type names when a text field is malformed."""
    result = live_script["_field_status"](
        [{"meternummer": value}], "meternummer", live_script["_valid_text"]
    )
    assert result == f"WARN (invalid optional field; expected nonempty string; observed {category})"


def test_dsmr_identity_availability_and_ambiguity(
    live_script: dict[str, object],
    synthetic_account: list[dict[str, object]],
) -> None:
    """Distinguish a single identity candidate from ambiguous or unavailable data."""
    field_results = live_script["_field_results"]
    results = field_results(synthetic_account)
    assert results["Electricity DSMR identity candidate"] == "PASS"
    assert results["Gas DSMR identity candidate"] == "PASS"
    assert results["Electricity DSMR main fuse mapping"].startswith("SKIP")
    assert results["Gas meter count availability (derived)"] == "PASS"
    gas = synthetic_account[0]["aansluitingen"]["gas"][0]
    gas["meters"].append({"meternummer": "second-synthetic-meter"})
    assert field_results(synthetic_account)["Gas DSMR identity candidate"].startswith("WARN")
    del gas["meters"][0]["meternummer"]
    assert field_results(synthetic_account)["Gas DSMR identity candidate"].startswith("SKIP")
    gas["meters"] = []
    results = field_results(synthetic_account)
    assert results["Gas meter count availability (derived)"] == "PASS"
    assert results["Gas DSMR identity candidate"].startswith("SKIP")


def test_active_contract_does_not_hide_unclassified_siblings(
    live_script: dict[str, object],
    synthetic_account: list[dict[str, object]],
) -> None:
    """Keep the confirmed active contract while flagging incomplete classification."""
    synthetic_account[0]["aansluitingen"]["gas"].append({"contract": None})
    assert live_script["_validate_account"](synthetic_account, True) is None
    results = live_script["_field_results"](synthetic_account)
    assert results["Gas contract coverage"] == "WARN (incomplete contract classification)"
    assert results["Gas EAN format"] == "PASS"
    assert results["Gas DSMR identity candidate"] == "SKIP (incomplete contract classification)"


@pytest.mark.parametrize(
    ("connection_fields", "expected"),
    [
        ({"levertTerug": False}, "SKIP (feed-in disabled)"),
        ({"levertTerug": False, "levertTerugVanaf": ""}, "SKIP (feed-in disabled)"),
        ({"levertTerug": False, "levertTerugVanaf": None}, "SKIP (feed-in disabled)"),
        ({"levertTerug": False, "levertTerugVanaf": "invalid"}, "SKIP (feed-in disabled)"),
        ({"levertTerug": True, "levertTerugVanaf": "2024-01-02T00:00:00Z"}, "PASS"),
        ({"levertTerug": True, "levertTerugVanaf": ""}, "WARN"),
        ({"levertTerug": True, "levertTerugVanaf": "2024-01-02"}, "WARN"),
        ({"levertTerug": True, "levertTerugVanaf": "2024-01-02T00:00:00"}, "WARN"),
        ({"levertTerug": True, "levertTerugVanaf": None}, "SKIP (null)"),
        ({"levertTerug": True}, "SKIP (missing)"),
        ({"levertTerug": None}, "SKIP (feed-in status unknown)"),
        ({"levertTerug": "false"}, "SKIP (feed-in status unknown)"),
        ({}, "SKIP (feed-in status unknown)"),
    ],
)
def test_feed_in_timestamp_applicability(
    live_script: dict[str, object],
    connection_fields: dict[str, object],
    expected: str,
) -> None:
    """Check optional feed-in dates only when feed-in is explicitly enabled."""
    payload = [{"aansluitingen": {"elektra": [
        {"contract": True, "ean": "000000000000000001", **connection_fields}
    ], "gas": []}}]
    results = live_script["_field_results"](payload)
    status = results["Electricity feed-in start timestamp"]
    assert status.startswith(expected)
    assert results["Electricity connection schema"] == "PASS"


@pytest.mark.parametrize(
    ("second_fields", "expected"),
    [
        ({"levertTerug": False, "levertTerugVanaf": ""}, "PASS"),
        ({"levertTerug": True}, "SKIP (missing)"),
        ({"levertTerug": True, "levertTerugVanaf": ""}, "WARN"),
        ({"levertTerug": None}, "SKIP (incomplete feed-in status)"),
        ({}, "SKIP (incomplete feed-in status)"),
    ],
)
def test_feed_in_timestamp_across_connections(
    live_script: dict[str, object],
    second_fields: dict[str, object],
    expected: str,
) -> None:
    """Do not let disabled or unclassified siblings distort applicable validation."""
    records = [
        {"levertTerug": True, "levertTerugVanaf": "2024-01-02T00:00:00Z"},
        second_fields,
    ]
    assert live_script["_feed_in_timestamp_status"](records).startswith(expected)


@pytest.mark.parametrize("enabled", [False, True])
async def test_feed_in_timestamp_on_both_reads(
    live_script: dict[str, object],
    synthetic_account: list[dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    enabled: bool,
) -> None:
    """Apply the same applicability rule before and after token renewal."""
    electricity = synthetic_account[0]["aansluitingen"]["elektra"][0]
    electricity["levertTerug"] = enabled
    electricity["levertTerugVanaf"] = "2024-01-02T00:00:00Z" if enabled else ""
    synthetic_account[0]["aansluitingen"]["gas"] = []

    class FakeCoordinator:
        """Return synthetic data for both API reads."""

        _async_update_data = AsyncMock(side_effect=[synthetic_account, synthetic_account])

    monkeypatch.setitem(
        live_script["_run_live_test"].__globals__,
        "LianderDataUpdateCoordinator",
        FakeCoordinator,
    )
    assert await live_script["_run_live_test"]("synthetic-user", "synthetic-password", False) == 0
    assert FakeCoordinator._async_update_data.await_count == 2
    output = capsys.readouterr().out
    status = "PASS" if enabled else "SKIP (feed-in disabled)"
    assert output.count(f"{status}: Electricity feed-in start timestamp") == 2
    assert "2024-01-02T00:00:00Z" not in output
