"""Base entities for Pro-Ject turntables."""

from __future__ import annotations

from typing import Any

from homeassistant.const import CONF_HOST, EntityCategory
from homeassistant.helpers.device_registry import (
    CONNECTION_NETWORK_MAC,
    DeviceInfo,
    format_mac,
)
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .access import async_check_access
from .const import DOMAIN, MANUFACTURER
from .coordinator import DeckCoordinator


class DeckEntity(CoordinatorEntity[DeckCoordinator]):
    """An entity of the turntable."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: DeckCoordinator, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        info = coordinator.info
        mac = format_mac(info.mac)
        self._attr_unique_id = f"{mac}_{key}"
        self._attr_translation_key = key
        host = coordinator.config_entry.data[CONF_HOST]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, mac)},
            connections={(CONNECTION_NETWORK_MAC, mac)},
            configuration_url=f"http://{f'[{host}]' if ':' in host else host}/",
            manufacturer=MANUFACTURER,
            name=info.name,
            sw_version=info.version,
        )


class DeckSettingEntity(DeckEntity):
    """A setting. Not everyone may be allowed to change it."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, coordinator: DeckCoordinator, path: str, description: EntityDescription
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._path = path

    @property
    def available(self) -> bool:
        """Return whether the setting was in the last reading."""
        return super().available and self._path in self.coordinator.data.settings

    @property
    def raw(self) -> Any:
        """Return the value as the turntable knows it."""
        return self.coordinator.data.settings.get(self._path)

    async def async_change(self, value: Any) -> None:
        """Change the setting, if the user may."""
        # Home Assistant sets the context just before the call, so read it first.
        context = self._context
        await async_check_access(
            self.hass, self.coordinator.config_entry.options, context
        )
        await self.coordinator.async_set(self._path, value)
