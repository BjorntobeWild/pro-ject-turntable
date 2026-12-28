"""The Pro-Ject streaming turntable integration."""

from __future__ import annotations

from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import format_mac

from .const import DOMAIN
from .coordinator import DeckConfigEntry, DeckCoordinator
from .deck import Deck, DeckError, NotADeckError

PLATFORMS = [Platform.NUMBER, Platform.SELECT, Platform.SWITCH]


async def async_setup_entry(hass: HomeAssistant, entry: DeckConfigEntry) -> bool:
    """Set up a turntable from a config entry."""
    deck = Deck(async_get_clientsession(hass), entry.data[CONF_HOST])
    try:
        info = await deck.async_identify()
    except NotADeckError as err:
        raise ConfigEntryError(
            translation_domain=DOMAIN, translation_key="wrong_device"
        ) from err
    except DeckError as err:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="update_failed",
            translation_placeholders={"error": str(err)},
        ) from err
    # The address may have been handed to another turntable since the last start.
    if format_mac(info.mac) != entry.unique_id:
        raise ConfigEntryError(
            translation_domain=DOMAIN, translation_key="wrong_device"
        )
    coordinator = DeckCoordinator(hass, entry, deck, info)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_create_background_task(
        hass, coordinator.async_listen(), f"{DOMAIN} listen"
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DeckConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
