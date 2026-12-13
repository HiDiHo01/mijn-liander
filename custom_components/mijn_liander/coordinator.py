"""Poll Mijn Liander with a fresh bearer token for each account read."""

import asyncio
import logging
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    API_AANSLUITINGEN_URL,
    API_LOGIN_URL,
    CONF_PASSWORD,
    CONF_USERNAME,
    DOMAIN,
    UPDATE_INTERVAL,
)
from .data import get_bearer_token, has_connection_list

_LOGGER = logging.getLogger(__name__)


class LianderDataUpdateCoordinator(DataUpdateCoordinator[list[object]]):
    """Fetch connections for one config entry without caching bearer tokens."""

    def __init__(self, hass: HomeAssistant, config_entry: ConfigEntry) -> None:
        """Initialize the coordinator with configuration and settings.

        Args:
            hass (HomeAssistant): Home Assistant instance.
            config_entry (ConfigEntry): Configuration entry for the integration.
        """
        self._username = config_entry.data[CONF_USERNAME]
        self._password = config_entry.data[CONF_PASSWORD]
        self.hass = hass
        self._session = async_get_clientsession(hass)

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
            config_entry=config_entry,
        )

    @staticmethod
    def _raise_for_status(response: aiohttp.ClientResponse) -> None:
        """Distinguish rejected authentication from retryable HTTP failures."""
        if response.status in (401, 403):
            raise ConfigEntryAuthFailed("Mijn Liander authentication was rejected.")
        response.raise_for_status()

    async def get_valid_token(self) -> str:
        """Request one opaque token for the current refresh over the managed session."""
        login_data = {"username": self._username, "password": self._password}
        timeout = aiohttp.ClientTimeout(total=10)
        try:
            async with (
                asyncio.timeout(10),
                self._session.post(API_LOGIN_URL, json=login_data, timeout=timeout) as response,
            ):
                self._raise_for_status(response)
                login_response: object = await response.json()
        except aiohttp.ClientError, TimeoutError, ValueError:
            # Suppress the upstream exception chain: it can contain request data.
            raise UpdateFailed("Unable to authenticate with Mijn Liander; retry later.") from None

        token = get_bearer_token(login_response)
        if token is None:
            raise UpdateFailed("Mijn Liander returned an invalid login response.")
        return token

    async def _async_update_data(self) -> list[object]:
        """Fetch account data, preserving authentication and retry semantics."""
        token = await self.get_valid_token()
        headers = {"Authorization": f"Bearer {token}"}
        timeout = aiohttp.ClientTimeout(total=10)

        try:
            async with (
                asyncio.timeout(10),
                self._session.get(API_AANSLUITINGEN_URL, headers=headers, timeout=timeout) as response,
            ):
                self._raise_for_status(response)
                data: object = await response.json()
        except aiohttp.ClientError, TimeoutError, ValueError:
            raise UpdateFailed("Unable to fetch Mijn Liander account data; retry later.") from None

        if not isinstance(data, list) or not any(has_connection_list(item) for item in data):
            raise UpdateFailed("Mijn Liander returned an invalid account response.")

        _LOGGER.debug("Data fetched successfully from Liander API")
        return data


# Example usage:
example_data: list[dict[str, Any]] = [
    {
        "adres": {
            "postcode": "1000 AAB",
            "straat": "Mijnstraat",
            "huisnummer": "1",
            "toevoeging": "",
            "plaats": "AMSTERDAM"
        },
        "aansluitingen": {
            "elektra": [
                {
                    "type": "ElektraAansluiting",
                    "ean": "123456789012345678",
                    "aansluitwaarde": "3x25A",
                    "status": "In bedrijf",
                    "netwerkkosten": "400.92",
                    "meters": [
                        {
                            "type": "Elektrameter",
                            "meternummer": "E0000000000000000",
                            "aantalTelwerken": 4,
                            "aantalFasen": "3"
                        }
                    ],
                    "maximaalVermogen": "17"
                }
            ],
            "gas": []
        }
    }
]
