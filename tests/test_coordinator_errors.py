"""Exercise retry, reauthentication and privacy at the real coordinator boundary."""

import json
import traceback
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import jwt
import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant.common import MockConfigEntry

from custom_components.mijn_liander.const import DOMAIN, SERVICE_NAME_GAS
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
    token = "synthetic-opaque-token"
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
    session.post.assert_called_once()
    assert session.get.call_count == (1 if operation == "data" else 0)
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


@pytest.mark.parametrize(
    "payload",
    [
        None, [], {}, {"jwt": None}, {"jwt": 42}, {"jwt": " "},
        {"jwt": "two words"}, {"jwt": "invalid\r\nvalue"}, {"jwt": "☀"},
    ],
)
async def test_invalid_login_payload_never_reaches_account_read(
    hass: HomeAssistant, entry: MockConfigEntry, session: MagicMock, payload: object
) -> None:
    """Reject invalid bearer syntax before attempting an authenticated read."""
    session.post.return_value.__aenter__.return_value.json.return_value = payload
    with patch(
        "custom_components.mijn_liander.coordinator.async_get_clientsession",
        return_value=session,
    ):
        coordinator = LianderDataUpdateCoordinator(hass, entry)
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    session.post.assert_called_once()
    session.get.assert_not_called()


@pytest.mark.parametrize("expiration", [True, "invalid", 10**30, 0, 1])
async def test_token_claims_never_control_refresh(
    hass: HomeAssistant, entry: MockConfigEntry, session: MagicMock, expiration: object
) -> None:
    """Leave claim validation to Liander and never reuse an old bearer token."""
    token = jwt.encode(
        {"exp": expiration},
        "synthetic-test-signing-key-32-characters",
        algorithm="HS256",
    )
    login = session.post.return_value.__aenter__.return_value
    login.json.side_effect = [{"jwt": token}, {"jwt": "next-opaque-token"}]
    with patch(
        "custom_components.mijn_liander.coordinator.async_get_clientsession",
        return_value=session,
    ):
        coordinator = LianderDataUpdateCoordinator(hass, entry)
    _reject(session, "data", 401)
    with pytest.raises(ConfigEntryAuthFailed) as caught:
        await coordinator._async_update_data()
    assert token not in "".join(traceback.format_exception(caught.value))
    assert session.post.call_count == session.get.call_count == 1
    assert session.get.call_args.kwargs["headers"] == {"Authorization": f"Bearer {token}"}
    response = session.get.return_value.__aenter__.return_value
    response.status = 200
    response.raise_for_status.side_effect = None
    assert await coordinator._async_update_data() is response.json.return_value
    assert session.post.call_count == session.get.call_count == 2
    assert session.get.call_args.kwargs["headers"] == {
        "Authorization": "Bearer next-opaque-token"
    }


@pytest.mark.parametrize(
    "payload",
    [
        None, {}, "invalid", [], [None], [{}], [{"aansluitingen": {}}],
        [{"aansluitingen": {"gas": [None], "elektra": "invalid"}}],
    ],
)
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
        session.post.assert_called_once()
        session.get.assert_called_once()
        assert entry.title == "Synthetic account"
        _reject(session, "data", 401)
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert not coordinator.last_update_success
        flows = list(entry.async_get_active_flows(hass, {SOURCE_REAUTH}))
        assert len(flows) == 1
        assert flows[0]["step_id"] == "reauth_confirm"
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("status", [401, 403, 429, 503])
async def test_legacy_title_is_private_before_setup_failure(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    session: MagicMock,
    status: int,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Hide the old email title before Core logs an authentication or retry error."""
    username = entry.data["username"]
    other = MockConfigEntry(domain=DOMAIN, title="Mijn Liander 1", unique_id="other")
    other.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        entry,
        title=f" {username.upper()} ",
        unique_id=username,
        data={**entry.data, "jwt_token": "old-opaque-token", "timeout": 12},
    )
    _reject(session, "login", status)
    with (
        caplog.at_level("INFO", logger="custom_components.mijn_liander"),
        patch(
            "custom_components.mijn_liander.coordinator.async_get_clientsession",
            return_value=session,
        ),
    ):
        assert not await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.title == "Mijn Liander 2"
    assert entry.unique_id == entry.data["username"] == username
    assert entry.data["timeout"] == 12
    assert "jwt_token" not in entry.data
    assert other.title == "Mijn Liander 1"
    assert username not in caplog.text.casefold()
    assert entry.data["password"] not in caplog.text
    assert "old-opaque-token" not in caplog.text


@pytest.mark.parametrize("invalid", [[], [None], [{}]])
async def test_unusable_account_retries_without_gas_cleanup(
    hass: HomeAssistant, entry: MockConfigEntry, session: MagicMock, invalid: object
) -> None:
    """Preserve the existing gas registry when the entire response is unusable."""
    registry = er.async_get(hass)
    gas = registry.async_get_or_create(
        "sensor", DOMAIN, f"{entry.unique_id}_gas_ean", config_entry=entry
    )
    session.get.return_value.__aenter__.return_value.json.return_value = invalid
    with patch(
        "custom_components.mijn_liander.coordinator.async_get_clientsession",
        return_value=session,
    ):
        assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert entry.entry_id not in hass.data.get(DOMAIN, {})
    assert registry.async_get(gas.entity_id) is not None


async def test_unknown_gas_preserves_registry_until_confirmed_absent(
    hass: HomeAssistant, entry: MockConfigEntry, session: MagicMock
) -> None:
    """Allow electricity updates and delay gas cleanup until reliable confirmation."""
    registry = er.async_get(hass)
    gas = registry.async_get_or_create(
        "sensor", DOMAIN, f"{entry.unique_id}_gas_ean", config_entry=entry
    )
    devices = dr.async_get(hass)
    device = devices.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, f"{entry.entry_id}_{SERVICE_NAME_GAS}")},
        model=SERVICE_NAME_GAS,
    )
    account = session.get.return_value.__aenter__.return_value.json
    connections = account.return_value[0]["aansluitingen"]
    connections["gas"] = [{"contract": None}]
    with patch(
        "custom_components.mijn_liander.coordinator.async_get_clientsession",
        return_value=session,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        coordinator = hass.data[DOMAIN][entry.entry_id]
        assert coordinator.last_update_success
        assert registry.async_get(gas.entity_id) is not None
        assert devices.async_get(device.id) is not None
        assert registry.async_get_entity_id("sensor", DOMAIN, f"{entry.unique_id}_electricity_ean")
        account.return_value = [{"aansluitingen": {**connections, "gas": []}}]
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        assert registry.async_get(gas.entity_id) is None
        assert devices.async_get(device.id) is None
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_incomplete_update_keeps_active_gas_and_valid_siblings(
    hass: HomeAssistant, entry: MockConfigEntry, session: MagicMock
) -> None:
    """Never infer contract removal when another account record is unclassified."""
    account = session.get.return_value.__aenter__.return_value.json
    valid = account.return_value[0]
    account.return_value = [None, valid]
    with patch(
        "custom_components.mijn_liander.coordinator.async_get_clientsession",
        return_value=session,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        registry = er.async_get(hass)
        gas_id = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.unique_id}_gas_ean")
        assert gas_id is not None
        coordinator = hass.data[DOMAIN][entry.entry_id]
        account.return_value = [None, {"aansluitingen": {"gas": []}}]
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert hass.data[DOMAIN][entry.entry_id] is coordinator
        assert registry.async_get(gas_id) is not None
        account.return_value = [valid]
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert hass.data[DOMAIN][entry.entry_id] is coordinator
        assert registry.async_get(gas_id) is not None
        assert await hass.config_entries.async_unload(entry.entry_id)
