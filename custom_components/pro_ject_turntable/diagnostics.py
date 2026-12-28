"""Diagnostics for Pro-Ject turntables."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .const import CONF_ACCESS, DEFAULT_ACCESS
from .coordinator import DeckConfigEntry
from .deck import AUTOPLAY_SPEAKER


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: DeckConfigEntry
) -> dict[str, Any]:
    """Return diagnostics without addresses, names of rooms or users."""
    coordinator = entry.runtime_data
    data = coordinator.data
    settings = dict(data.settings)
    if settings.get(AUTOPLAY_SPEAKER):
        settings[AUTOPLAY_SPEAKER] = "**REDACTED**"
    return {
        "version": coordinator.info.version,
        "access": entry.options.get(CONF_ACCESS, DEFAULT_ACCESS),
        "last_update_success": coordinator.last_update_success,
        "is_on": data.is_on,
        "speakers_found": len(data.speakers),
        "settings": settings,
    }
