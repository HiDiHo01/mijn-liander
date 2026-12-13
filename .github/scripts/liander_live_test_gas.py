"""Run a read-only smoke test against the production Mijn Liander API."""

import asyncio
import logging
import os
from datetime import UTC, datetime

import aiohttp

from custom_components.mijn_liander.coordinator import LianderDataUpdateCoordinator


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


async def _run_live_test(username: str, password: str) -> int:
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
            if not _validate_connections(await coordinator._async_update_data()):
                print("Live test failed: unexpected account response structure.")
                return 1

            stage = "token renewal and second account read"
            coordinator._token_expiry = datetime.now(UTC)
            if not _validate_connections(await coordinator._async_update_data()):
                print("Live test failed: unexpected response after renewal.")
                return 1
    except Exception:
        # The CLI boundary must never emit raw API exceptions or tracebacks.
        print(f"Live test failed during {stage}.")
        return 1

    print("Live test passed: authentication, account reads and token renewal.")
    return 0


def main() -> int:
    """Require credentials and return only a sanitized test status."""
    logging.disable(logging.CRITICAL)
    username = os.environ.pop("LIANDER_USERNAME_A", "")
    password = os.environ.pop("LIANDER_PASSWORD_A", "")
    if not username.strip() or not password:
        print("Live test failed: both Liander environment secrets are required.")
        return 1

    return asyncio.run(_run_live_test(username, password))


if __name__ == "__main__":
    raise SystemExit(main())
