"""The Mijn Liander integration."""
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import (
    COMPONENT_TITLE,
    CONF_USERNAME,
    DOMAIN,
    PLATFORMS,
    SERVICE_NAME_GAS,
    SERVICE_NAME_USER,
)
from .coordinator import LianderDataUpdateCoordinator
from .gas import get_contract_state
from .migration import async_migrate_registry, remove_inactive_gas_registry_entries

_LOGGER = logging.getLogger(__name__)


def next_account_title(hass: HomeAssistant) -> str:
    """Choose a distinct display name without embedding account identifiers."""
    titles = {entry.title for entry in hass.config_entries.async_entries(DOMAIN)}
    index = 1
    while (title := f"{COMPONENT_TITLE} {index}") in titles:
        index += 1
    return title


def account_data_without_token(entry: ConfigEntry) -> dict[str, object]:
    """Preserve settings and migration flags while dropping obsolete bearer data."""
    return {key: value for key, value in entry.data.items() if key != "jwt_token"}


def _prepare_account(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Replace legacy email titles before Home Assistant can log setup failures."""
    username = entry.data.get(CONF_USERNAME)
    title = entry.title
    if isinstance(username, str) and title.strip().casefold() == username.strip().casefold():
        title = next_account_title(hass)
    if title != entry.title or "jwt_token" in entry.data:
        hass.config_entries.async_update_entry(
            entry, title=title, data=account_data_without_token(entry)
        )


async def async_setup_coordinator(hass: HomeAssistant, entry: ConfigEntry
                                  ) -> LianderDataUpdateCoordinator:
    """Set up the Liander data update coordinator."""
    coordinator = LianderDataUpdateCoordinator(hass, entry)

    await coordinator.async_config_entry_first_refresh()
    return coordinator


async def async_remove_config_entry_device(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    device_entry: dr.DeviceEntry,
) -> bool:
    """Allow removal of Mijn Liander service-group devices from Home Assistant."""
    if device_entry.config_entry_id != config_entry.entry_id:
        return False

    allowed_identifiers = {
        (DOMAIN, config_entry.entry_id),
        (DOMAIN, f"{config_entry.entry_id}_{SERVICE_NAME_USER}"),
        (DOMAIN, f"{config_entry.entry_id}_{SERVICE_NAME_GAS}"),
    }
    return bool(device_entry.identifiers & allowed_identifiers)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Mijn Liander from a config entry."""
    _LOGGER.debug(
        "Setting up Liander component for entry: %s", entry.entry_id)
    _prepare_account(hass, entry)
    coordinator = await async_setup_coordinator(hass, entry)

    # Avoid overwriting hass.data[DOMAIN] entirely
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = coordinator
    gas_contract_active = get_contract_state(coordinator.data, "gas")
    await async_migrate_registry(hass, entry, preserve_gas=gas_contract_active is None)
    if gas_contract_active is False:
        remove_inactive_gas_registry_entries(hass, entry)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _async_monitor_gas_contract(
        hass, entry, coordinator, gas_contract_active
    )
    return True


def _async_monitor_gas_contract(
    hass: HomeAssistant,
    entry: ConfigEntry,
    coordinator: LianderDataUpdateCoordinator,
    configured_gas_contract_active: bool | None,
) -> None:
    """Reload platforms when the account gains or loses an active gas contract."""
    gas_contract_active = configured_gas_contract_active
    reload_pending = False

    async def reload_entry(previous_state: bool | None) -> None:
        """Reload the config entry and allow retry if the reload fails."""
        nonlocal gas_contract_active, reload_pending
        try:
            if not await hass.config_entries.async_reload(entry.entry_id):
                _LOGGER.error(
                    "Could not reload Mijn Liander after the gas contract "
                    "state changed for config entry %s",
                    entry.entry_id,
                )
                gas_contract_active = previous_state
        finally:
            reload_pending = False

    def handle_coordinator_update() -> None:
        """Reload entity platforms when gas contract availability changes."""
        nonlocal gas_contract_active, reload_pending
        current_state = get_contract_state(coordinator.data, "gas")
        if current_state is None or current_state == gas_contract_active or reload_pending:
            return

        previous_state = gas_contract_active
        gas_contract_active = current_state
        reload_pending = True
        hass.async_create_task(reload_entry(previous_state))

    entry.async_on_unload(
        coordinator.async_add_listener(handle_coordinator_update)
    )


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Handle unloading a config entry."""
    _LOGGER.debug("Unloading entry: %s", entry.entry_id)

    # Remove coordinator from hass.data
    if entry.entry_id in hass.data[DOMAIN]:
        hass.data[DOMAIN].pop(entry.entry_id)

    # Unload the platforms for the entry (e.g., sensor, binary_sensor)
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    return unload_ok
