"""Switches for Pro-Ject turntables."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import deck
from .coordinator import DeckConfigEntry, DeckCoordinator
from .entity import DeckEntity, DeckSettingEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class DeckSwitchDescription(SwitchEntityDescription):
    """Describe a setting that is on or off."""

    path: str


SWITCHES = (
    DeckSwitchDescription(key="autoplay", path=deck.AUTOPLAY),
    DeckSwitchDescription(key="lossless", path=deck.LOSSLESS),
    DeckSwitchDescription(key="second_stream", path=deck.SECOND_STREAM),
    DeckSwitchDescription(
        key="mute", path=deck.MUTE, entity_registry_enabled_default=False
    ),
    DeckSwitchDescription(
        key="loudness", path=deck.LOUDNESS, entity_registry_enabled_default=False
    ),
    DeckSwitchDescription(
        key="equalizer", path=deck.EQUALIZER, entity_registry_enabled_default=False
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DeckConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switches."""
    coordinator = entry.runtime_data
    async_add_entities([DeckPower(coordinator, "power")])
    async_add_entities(
        DeckSwitch(coordinator, description.path, description)
        for description in SWITCHES
        if description.path in coordinator.data.settings
    )


class DeckPower(DeckEntity, SwitchEntity):
    """On, or in network standby. Everyone may use this one."""

    @property
    def is_on(self) -> bool:
        """Return whether the turntable is on."""
        return self.coordinator.data.is_on

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Wake the turntable."""
        await self.coordinator.async_set_power(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Put the turntable in standby."""
        await self.coordinator.async_set_power(False)


class DeckSwitch(DeckSettingEntity, SwitchEntity):
    """A setting that is on or off."""

    def __init__(
        self,
        coordinator: DeckCoordinator,
        path: str,
        description: DeckSwitchDescription,
    ) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, path, description)

    @property
    def is_on(self) -> bool | None:
        """Return whether the setting is on."""
        return self.raw if isinstance(self.raw, bool) else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the setting on."""
        await self.async_change(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the setting off."""
        await self.async_change(False)
