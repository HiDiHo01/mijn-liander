"""Exercise retry, reauthentication and privacy at the real coordinator boundary."""

import json
import traceback
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import jwt
import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant.common import MockConfigEntry

from custom_components.mijn_liander.const import DOMAIN
from custom_components.mijn_liander.coordinator import LianderDataUpdateCoordinator

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

PRIVATE_ERROR = "synthetic-private-upstream-message"


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """Register a synthetic account without using production credentials."""
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        title="Synthetic account",
        unique_id="synthetic-account",
        data={"username": "synthetic@example.invalid", "password": "synthetic-password"},
    )
    config_entry.add_to_hass(hass)
    return config_entry


@pytest.fixture
def session() -> MagicMock:
    """Provide successful mocked login and account responses by default."""
    token = jwt.encode(
        {"exp": (datetime.now(UTC) + timedelta(hours=1)).timestamp()},
        "synthetic-test-signing-key-32-characters",
        algorithm="HS256",
    )
    payload = json.loads(
        (Path(__file__).parent / "fixtures" / "liander_account.json").read_text(
            encoding="utf-8"
        )
    )
    client = MagicMock()
    for method, data in ((client.post, {"jwt": token}), (client.get, payload)):
        response = MagicMock(status=200)
        response.json = AsyncMock(return_value=data)
        method.return_value.__aenter__.return_value = response
    return client


def _reject(session: MagicMock, operation: str, status: int) -> MagicMock:
    """Configure a synthetic HTTP rejection with deliberately sensitive text."""
    method = session.post if operation == "login" else session.get
    response = method.return_value.__aenter__.return_value
    response.status = status
    response.raise_for_status.side_effect = aiohttp.ClientResponseError(
        request_info=MagicMock(real_url="https://example.invalid"),
        history=(),
        status=status,
        message=PRIVATE_ERROR,
    )
    return response


@pytest.mark.parametrize("operation", ["login", "data"])
@pytest.mark.parametrize("status", [401, 403, 429, 500, 503])
async def test_http_failure_classification(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    session: MagicMock,
    operation: str,
    status: int,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Only authentication failures trigger reauth; other HTTP errors can retry."""
    response = _reject(session, operation, status)
    with patch(
        "custom_components.mijn_liander.coordinator.async_get_clientsession",
        return_value=session,
    ):
        coordinator = LianderDataUpdateCoordinator(hass, entry)
    expected_error = ConfigEntryAuthFailed if status in (401, 403) else UpdateFailed
    with pytest.raises(expected_error) as caught:
        await coordinator._async_update_data()
    response.json.assert_not_awaited()
    if status in (401, 403):
        response.raise_for_status.assert_not_called()
    else:
        response.raise_for_status.assert_called_once()
        assert caught.value.__suppress_context__
    assert PRIVATE_ERROR not in str(caught.value)
    assert PRIVATE_ERROR not in "".join(traceback.format_exception(caught.value))
    assert PRIVATE_ERROR not in caplog.text


@pytest.mark.parametrize("operation", ["login", "data"])
@pytest.mark.parametrize("status", [401, 403])
async def test_setup_auth_failure_starts_real_reauth(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    session: MagicMock,
    operation: str,
    status: int,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Exercise Home Assistant's actual setup and config-flow machinery."""
    _reject(session, operation, status)
    with patch(
        "custom_components.mijn_liander.coordinator.async_get_clientsession",
        return_value=session,
    ):
        assert not await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    flows = list(entry.async_get_active_flows(hass, {SOURCE_REAUTH}))
    assert len(flows) == 1
    assert flows[0]["step_id"] == "reauth_confirm"
    assert entry.entry_id not in hass.data.get(DOMAIN, {})
    assert PRIVATE_ERROR not in caplog.text


@pytest.mark.parametrize("operation", ["login", "data"])
async def test_retryable_setup_can_recover(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    session: MagicMock,
    operation: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """An unavailable service must enter setup retry instead of permanent failure."""
    response = _reject(session, operation, 503)
    with patch(
        "custom_components.mijn_liander.coordinator.async_get_clientsession",
        return_value=session,
    ):
        assert not await hass.config_entries.async_setup(entry.entry_id)
        assert entry.state is ConfigEntryState.SETUP_RETRY
        assert entry.entry_id not in hass.data.get(DOMAIN, {})
        assert not list(entry.async_get_active_flows(hass, {SOURCE_REAUTH}))
        response.status = 200
        response.raise_for_status.side_effect = None
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        assert entry.entry_id in hass.data[DOMAIN]
        assert await hass.config_entries.async_unload(entry.entry_id)
    assert PRIVATE_ERROR not in caplog.text


@pytest.mark.parametrize("operation", ["login", "data"])
@pytest.mark.parametrize("error_type", [aiohttp.ClientConnectionError, TimeoutError, ValueError])
async def test_transport_and_json_errors_are_sanitized(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    session: MagicMock,
    operation: str,
    error_type: type[Exception],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Do not leak raw response exceptions into Home Assistant's debug logs."""
    method = session.post if operation == "login" else session.get
    method.return_value.__aenter__.return_value.json.side_effect = error_type(PRIVATE_ERROR)
    with patch(
        "custom_components.mijn_liander.coordinator.async_get_clientsession",
        return_value=session,
    ):
        coordinator = LianderDataUpdateCoordinator(hass, entry)
    with caplog.at_level("DEBUG"), pytest.raises(UpdateFailed) as caught:
        await coordinator._async_update_data()
    assert caught.value.__suppress_context__
    assert PRIVATE_ERROR not in str(caught.value)
    assert PRIVATE_ERROR not in caplog.text


@pytest.mark.parametrize("payload", [None, [], {}, {"jwt": None}, {"jwt": 42}, {"jwt": " "}])
async def test_invalid_login_payload_preserves_token_state(
    hass: HomeAssistant, entry: MockConfigEntry, session: MagicMock, payload: object
) -> None:
    """Never install an invalid token before validating its response."""
    session.post.return_value.__aenter__.return_value.json.return_value = payload
    with patch(
        "custom_components.mijn_liander.coordinator.async_get_clientsession",
        return_value=session,
    ):
        coordinator = LianderDataUpdateCoordinator(hass, entry)
    with pytest.raises(UpdateFailed):
        await coordinator._async_renew_token()
    assert coordinator._token is None
    assert coordinator._token_expiry is None


@pytest.mark.parametrize("expiration", [True, "invalid", 10**30])
async def test_invalid_token_expiry_is_sanitized(
    hass: HomeAssistant, entry: MockConfigEntry, session: MagicMock, expiration: object
) -> None:
    """Reject malformed expiry metadata without replacing the existing token."""
    token = jwt.encode(
        {"exp": expiration},
        "synthetic-test-signing-key-32-characters",
        algorithm="HS256",
    )
    session.post.return_value.__aenter__.return_value.json.return_value = {"jwt": token}
    with patch(
        "custom_components.mijn_liander.coordinator.async_get_clientsession",
        return_value=session,
    ):
        coordinator = LianderDataUpdateCoordinator(hass, entry)
    coordinator._token = "synthetic-existing-token"
    expiry = datetime.now(UTC)
    coordinator._token_expiry = expiry
    with pytest.raises(UpdateFailed) as caught:
        await coordinator._async_renew_token()
    assert token not in str(caught.value)
    assert coordinator._token == "synthetic-existing-token"
    assert coordinator._token_expiry is expiry


@pytest.mark.parametrize("payload", [None, {}, "invalid"])
async def test_invalid_account_response(
    hass: HomeAssistant, entry: MockConfigEntry, session: MagicMock, payload: object
) -> None:
    """Reject invalid top-level responses instead of treating them as empty accounts."""
    session.get.return_value.__aenter__.return_value.json.return_value = payload
    with patch(
        "custom_components.mijn_liander.coordinator.async_get_clientsession",
        return_value=session,
    ):
        coordinator = LianderDataUpdateCoordinator(hass, entry)
    with pytest.raises(UpdateFailed, match="invalid account response"):
        await coordinator._async_update_data()


async def test_loaded_entry_starts_reauth_on_refresh(
    hass: HomeAssistant, entry: MockConfigEntry, session: MagicMock
) -> None:
    """Trigger the real reauth flow when credentials fail after successful setup."""
    with patch(
        "custom_components.mijn_liander.coordinator.async_get_clientsession",
        return_value=session,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        coordinator = hass.data[DOMAIN][entry.entry_id]
        _reject(session, "data", 401)
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert not coordinator.last_update_success
        flows = list(entry.async_get_active_flows(hass, {SOURCE_REAUTH}))
        assert len(flows) == 1
        assert flows[0]["step_id"] == "reauth_confirm"
        assert await hass.config_entries.async_unload(entry.entry_id)
