"""Run a read-only smoke test against the production Mijn Liander API."""

import asyncio
import logging
import os
from datetime import UTC, datetime

import aiohttp

from custom_components.mijn_liander.coordinator import LianderDataUpdateCoordinator
from custom_components.mijn_liander.gas import has_active_gas_contract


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
            error = _validate_account(await coordinator._async_update_data(), expect_gas)
            if error is not None:
                print(f"Live test failed during {stage}: {error}.")
                return 1

            stage = "token renewal and second account read"
            coordinator._token_expiry = datetime.now(UTC)
            error = _validate_account(await coordinator._async_update_data(), expect_gas)
            if error is not None:
                print(f"Live test failed during {stage}: {error}.")
                return 1
    except Exception:
        # The CLI boundary must never emit raw API exceptions or tracebacks.
        print(f"Live test failed during {stage}.")
        return 1

    print("Live test passed: authentication, account reads, contract expectations and token renewal.")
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
