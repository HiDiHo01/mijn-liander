"""Run a read-only smoke test against the production Mijn Liander API."""

import asyncio
import logging
import os
from collections.abc import Callable
from datetime import UTC, datetime

import aiohttp

from custom_components.mijn_liander.coordinator import LianderDataUpdateCoordinator
from custom_components.mijn_liander.data import get_mapping_list
from custom_components.mijn_liander.gas import has_active_gas_contract
from custom_components.mijn_liander.sensor import _parse_numeric_value, _parse_timestamp


def _validate_connections(payload: object) -> bool:
    """Check the account response shape without exposing account data."""
    return isinstance(payload, list) and bool(payload) and all(
        isinstance(account, dict)
        and isinstance(account.get("aansluitingen"), dict)
        and any(kind in account["aansluitingen"] for kind in ("elektra", "gas"))
        and all(
            isinstance(account["aansluitingen"][kind], list)
            and all(
                isinstance(connection, dict)
                for connection in account["aansluitingen"][kind]
            )
            for kind in ("elektra", "gas")
            if kind in account["aansluitingen"]
        )
        for account in payload
    )


def _contract_flags(account: object, kind: str) -> list[bool | None]:
    """Collect explicit boolean contract flags or unknown states for one address."""
    if not isinstance(account, dict):
        return [None]
    connections = account.get("aansluitingen")
    if not isinstance(connections, dict):
        return [None]
    records = connections.get(kind)
    if not isinstance(records, list):
        return [None]
    return [
        record["contract"]
        if isinstance(record, dict) and isinstance(record.get("contract"), bool)
        else None
        for record in records
    ]


def _active_contract_state(payload: object, kind: str) -> bool | None:
    """Distinguish confirmed absence from unknown contract data."""
    if not isinstance(payload, list) or not payload:
        return None
    flags = [flag for account in payload for flag in _contract_flags(account, kind)]
    if True in flags:
        return True
    if None in flags:
        return None
    return False


def _validate_account(payload: object, expect_gas: bool) -> str | None:
    """Return a static error message when the configured account does not match."""
    if not _validate_connections(payload):
        return "unexpected account response structure"
    if _active_contract_state(payload, "elektra") is not True:
        return "active electricity contract not confirmed"
    gas_state = _active_contract_state(payload, "gas")
    if gas_state is None:
        return "active gas contract state could not be determined"
    if has_active_gas_contract(payload) is not expect_gas:
        return "active gas contract does not match configured expectation"
    return None


def _valid_text(value: object) -> bool:
    """Require a nonempty string without assuming a specific model or capacity."""
    return isinstance(value, str) and bool(value.strip())


def _valid_ean(value: object) -> bool:
    """Validate an EAN identifier as 18 ASCII digits without converting to int."""
    return (
        isinstance(value, str)
        and len(value) == 18
        and value.isascii()
        and value.isdigit()
    )


def _valid_number(value: object) -> bool:
    """Use the production sensor's finite numeric parser."""
    return _parse_numeric_value(value) is not None


def _valid_capacity(value: object) -> bool:
    """Reject negative and non-finite physical capacity values."""
    number = _parse_numeric_value(value)
    return number is not None and number >= 0


def _valid_count(value: object) -> bool:
    """Accept an explicit nonnegative integer count, not a boolean."""
    return type(value) is int and value >= 0


def _valid_phase_count(value: object) -> bool:
    """Accept one to three phases represented by a string or integer."""
    return (
        type(value) is int and 1 <= value <= 3
        or isinstance(value, str) and value in {"1", "2", "3"}
    )


def _valid_bool(value: object) -> bool:
    """Accept only explicit API booleans, including false."""
    return isinstance(value, bool)


def _valid_timestamp(value: object) -> bool:
    """Require the same timezone-aware timestamp accepted by the sensor."""
    return _parse_timestamp(value) is not None


def _valid_mapping_list(value: object) -> bool:
    """Use the production list validator, including explicitly empty lists."""
    return get_mapping_list(value) is not None


# Static names only: never use a remote key or value as a log label.
FieldCheck = tuple[str, str, Callable[[object], bool]]

_CONNECTION_CHECKS: tuple[FieldCheck, ...] = (
    ("Connection capacity", "aansluitwaarde", _valid_text),
    ("Connection status", "status", _valid_text),
    ("Connection type", "type", _valid_text),
    ("Network costs", "netwerkkosten", _valid_number),
    ("Contract flag", "contract", _valid_bool),
    ("Meter reading permission", "toestemmingVoorUitlezen", _valid_bool),
    ("Meter fault check permission", "meterstoringscheckToegestaan", _valid_bool),
    ("Contractless cases", "contractloosCases", _valid_mapping_list),
    ("Meter list structure", "meters", _valid_mapping_list),
)
_ELECTRICITY_CHECKS: tuple[FieldCheck, ...] = (
    ("Maximum power", "maximaalVermogen", _valid_capacity),
    ("Feed-in flag", "levertTerug", _valid_bool),
    ("Smart meter request permission", "nieuweSlimmeMeterAanvragenToegestaan", _valid_bool),
    ("Generation installations", "opwekinstallaties", _valid_mapping_list),
    ("Storage installations", "opslaginstallaties", _valid_mapping_list),
)
_GAS_CHECKS: tuple[FieldCheck, ...] = (
    ("Maximum capacity", "maximaleCapaciteit", _valid_capacity),
)
_METER_CHECKS: tuple[FieldCheck, ...] = (
    ("Meter number", "meternummer", _valid_text),
    ("Meter type", "type", _valid_text),
    ("Register count", "aantalTelwerken", _valid_count),
    ("Smart meter flag", "slimmeMeter", _valid_bool),
)
_ELECTRICITY_METER_CHECKS: tuple[FieldCheck, ...] = (
    ("Phase count", "aantalFasen", _valid_phase_count),
    ("GPRS flag", "gprs", _valid_bool),
    ("Feed-in suitability", "geschiktVoorTerugleveren", _valid_bool),
    ("Dual tariff suitability", "geschiktVoorDubbeltarief", _valid_bool),
    ("Net metering flag", "salderingsregeling", _valid_bool),
)


_EXPECTED_TYPES: dict[Callable[[object], bool], str] = {
    _valid_text: "nonempty string",
    _valid_ean: "18-digit ASCII string",
    _valid_number: "finite number or numeric string",
    _valid_capacity: "nonnegative finite number or numeric string",
    _valid_count: "nonnegative integer",
    _valid_phase_count: "phase count 1–3 as integer or string",
    _valid_bool: "boolean",
    _valid_timestamp: "timezone-aware timestamp string",
    _valid_mapping_list: "list of objects",
}


def _type_category(value: object) -> str:
    """Return only a fixed JSON type category, never an upstream type name."""
    for value_type, category in (
        (bool, "boolean"),
        (str, "string"),
        (int, "integer"),
        (float, "number"),
        (list, "array"),
        (dict, "object"),
    ):
        if isinstance(value, value_type):
            return category
    return "null" if value is None else "other"


def _invalid_field_detail(
    values: list[object], validator: Callable[[object], bool]
) -> str:
    """Describe an optional schema violation without revealing actual values."""
    expected = _EXPECTED_TYPES.get(validator, "valid field")
    observed = ", ".join(sorted({_type_category(value) for value in values}))
    return f"expected {expected}; observed {observed}"


def _field_status(
    records: list[dict[str, object]],
    key: str,
    validator: Callable[[object], bool],
    *,
    required: bool = False,
) -> str:
    """Aggregate field validity without exposing values or masking incomplete data."""
    missing = not records or any(key not in record for record in records)
    null = any(key in record and record[key] is None for record in records)
    invalid = [
        record[key]
        for record in records
        if key in record and record[key] is not None and not validator(record[key])
    ]
    if required and (missing or null or invalid):
        return "FAIL (required field missing, null or invalid)"
    if invalid:
        return f"WARN (invalid optional field; {_invalid_field_detail(invalid, validator)})"
    if missing and null:
        return "SKIP (missing and null)"
    if missing:
        return "SKIP (missing)"
    if null:
        return "SKIP (null)"
    return "PASS"


def _feed_in_timestamp_status(connections: list[dict[str, object]]) -> str:
    """Check dates only for connections with explicitly enabled feed-in."""
    enabled = [
        connection for connection in connections
        if connection.get("levertTerug") is True
    ]
    unknown = any(
        not isinstance(connection.get("levertTerug"), bool)
        for connection in connections
    )
    if not enabled:
        return (
            "SKIP (feed-in status unknown)"
            if unknown
            else "SKIP (feed-in disabled)"
        )
    status = _field_status(enabled, "levertTerugVanaf", _valid_timestamp)
    if unknown and status == "PASS":
        return "SKIP (incomplete feed-in status)"
    return status


def _active_records(payload: list[dict[str, object]], kind: str) -> list[dict[str, object]]:
    """Collect all explicitly active connections across validated addresses."""
    active: list[dict[str, object]] = []
    for account in payload:
        services = account.get("aansluitingen")
        if not isinstance(services, dict):
            continue
        records = get_mapping_list(services.get(kind))
        if records is not None:
            active.extend(record for record in records if record.get("contract") is True)
    return active


def _meters_for_connection(connection: dict[str, object]) -> list[dict[str, object]]:
    """Inspect valid siblings even when a meter list contains malformed records."""
    raw_meters = connection.get("meters")
    if not isinstance(raw_meters, list) or not raw_meters:
        return [{}]
    return [meter if isinstance(meter, dict) else {} for meter in raw_meters]


def _meter_records(connections: list[dict[str, object]]) -> list[dict[str, object]]:
    """Collect every meter, retaining placeholders for incomplete data."""
    return [
        meter
        for connection in connections
        for meter in _meters_for_connection(connection)
    ]


def _dsmr_identity_status(
    connections: list[dict[str, object]], meters: list[dict[str, object]]
) -> str:
    """Check whether identifiers are available for an unambiguous single candidate."""
    if _field_status(connections, "ean", _valid_ean, required=True) != "PASS":
        return "SKIP (invalid connection identity)"
    if _field_status(meters, "meternummer", _valid_text) != "PASS":
        return "SKIP (incomplete or invalid meter identity)"
    if len(connections) != 1 or len(meters) != 1:
        return "WARN (multiple candidates; explicit selection required)"
    return "PASS"


def _contract_coverage_status(payload: object, kind: str) -> str:
    """Report unclassified siblings even when another active contract is confirmed."""
    if not isinstance(payload, list):
        return "SKIP (missing)"
    flags = [flag for account in payload for flag in _contract_flags(account, kind)]
    if None in flags:
        return "WARN (incomplete contract classification)"
    return "PASS" if True in flags else "SKIP (no active contract)"


def _schema_status(records: list[dict[str, object]], known_keys: set[str]) -> str:
    """Report unrecognized schema fields without printing their names or values."""
    if any(record.keys() - known_keys for record in records):
        return "WARN (unrecognized fields)"
    return "PASS" if records else "SKIP (missing)"


def _service_results(
    connections: list[dict[str, object]], *, electricity: bool, coverage: str
) -> dict[str, str]:
    """Validate all active connection and meter fields for one service."""
    label = "Electricity" if electricity else "Gas"
    if not connections:
        return {f"{label} fields": "SKIP (no active contract)"}

    service_checks = _ELECTRICITY_CHECKS if electricity else _GAS_CHECKS
    connection_checks = _CONNECTION_CHECKS + service_checks
    meter_checks = _METER_CHECKS + (_ELECTRICITY_METER_CHECKS if electricity else ())
    meters = _meter_records(connections)
    results = {
        f"{label} EAN format": _field_status(connections, "ean", _valid_ean, required=True)
    }
    for name, key, validator in connection_checks:
        results[f"{label} {name.lower()}"] = _field_status(connections, key, validator)
    for name, key, validator in meter_checks:
        results[f"{label} {name.lower()}"] = _field_status(meters, key, validator)

    connection_keys = {key for _, key, _ in connection_checks} | {"ean"}
    if electricity:
        connection_keys.add("levertTerugVanaf")
        results["Electricity feed-in start timestamp"] = _feed_in_timestamp_status(
            connections
        )
    results[f"{label} connection schema"] = _schema_status(connections, connection_keys)
    meter_schema = _schema_status(
        [meter for meter in meters if meter],
        {key for _, key, _ in meter_checks},
    )
    if meter_schema == "PASS" and any(not meter for meter in meters):
        meter_schema = "SKIP (incomplete meter data)"
    results[f"{label} meter schema"] = meter_schema
    # The sensor derives its count from the same validated list, including zero.
    results[f"{label} meter count availability (derived)"] = results[
        f"{label} meter list structure"
    ]
    results[f"{label} DSMR identity candidate"] = (
        "SKIP (incomplete contract classification)"
        if coverage.startswith("WARN")
        else _dsmr_identity_status(connections, meters)
    )
    if electricity:
        results["Electricity DSMR main fuse mapping"] = "SKIP (not explicitly verified)"
    return results


def _field_results(payload: object) -> dict[str, str]:
    """Return sanitized results for both services from an already validated response."""
    accounts = get_mapping_list(payload) or []
    services = [
        account["aansluitingen"]
        for account in accounts
        if isinstance(account.get("aansluitingen"), dict)
    ]
    electricity_coverage = _contract_coverage_status(accounts, "elektra")
    gas_coverage = _contract_coverage_status(accounts, "gas")
    return {
        "Account schema": _schema_status(accounts, {"adres", "aansluitingen"}),
        "Connection services schema": _schema_status(services, {"elektra", "gas"}),
        "Electricity contract coverage": electricity_coverage,
        "Gas contract coverage": gas_coverage,
        **_service_results(
            _active_records(accounts, "elektra"), electricity=True,
            coverage=electricity_coverage,
        ),
        **_service_results(
            _active_records(accounts, "gas"), electricity=False,
            coverage=gas_coverage,
        ),
    }


def _report_read(payload: object, expect_gas: bool, stage: str) -> bool:
    """Print independent stage checks and reject required contract or field failures."""
    print(f"--- {stage} ---")
    error = _validate_account(payload, expect_gas)
    if error is not None:
        print(f"Live test failed during {stage}: {error}.")
        return False

    print("PASS: Connection response structure")
    print("PASS: Electricity active contract")
    print("PASS: Gas active contract" if expect_gas else "PASS: No active gas contract")
    results = _field_results(payload)
    for label, status in results.items():
        print(f"{status}: {label}")
    return not any(status.startswith("FAIL") for status in results.values())


async def _run_live_test(
    username: str, password: str, expect_gas: bool
) -> int:
    """Exercise the production coordinator's authentication, reads and renewal."""
    stage = "initializing the HTTP client"
    try:
        async with aiohttp.ClientSession() as session:
            # Exercise the actual API methods without a Home Assistant runtime.
            coordinator = object.__new__(LianderDataUpdateCoordinator)
            coordinator._session = session
            coordinator._username = username
            coordinator._password = password
            coordinator._token = None
            coordinator._token_expiry = None

            stage = "authentication and initial account read"
            if not _report_read(await coordinator._async_update_data(), expect_gas, stage):
                return 1

            stage = "token renewal and second account read"
            coordinator._token_expiry = datetime.now(UTC)
            if not _report_read(await coordinator._async_update_data(), expect_gas, stage):
                return 1
    except Exception:
        # The CLI boundary must never emit raw API exceptions or tracebacks.
        print(f"Live test failed during {stage}.")
        return 1

    print("Live test passed: authentication, required field checks, contract expectations and token renewal.")
    return 0


def main() -> int:
    """Require credentials and return only a sanitized test status."""
    logging.disable(logging.CRITICAL)
    username = os.environ.pop("LIANDER_USERNAME", "")
    password = os.environ.pop("LIANDER_PASSWORD", "")
    if not username.strip() or not password:
        print("Live test failed: both Liander environment secrets are required.")
        return 1

    gas_expectation = os.environ.get("LIANDER_EXPECT_GAS")
    if gas_expectation not in ("true", "false"):
        print("Live test failed: LIANDER_EXPECT_GAS must be true or false.")
        return 1

    return asyncio.run(_run_live_test(username, password, gas_expectation == "true"))


if __name__ == "__main__":
    raise SystemExit(main())
