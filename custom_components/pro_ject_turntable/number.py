"""Numbers for Pro-Ject turntables.

It is not certain that every model does something with these, so they are off
until someone turns them on.
"""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.number import (
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import deck
from .coordinator import DeckConfigEntry, DeckCoordinator
from .entity import DeckSettingEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class DeckNumberDescription(NumberEntityDescription):
    """Describe a setting with a number."""

    path: str


def _tone(key: str, path: str) -> DeckNumberDescription:
    return DeckNumberDescription(
        key=key,
        path=path,
        native_min_value=-10,
        native_max_value=10,
        native_step=0.5,
        entity_registry_enabled_default=False,
    )


NUMBERS = (
    DeckNumberDescription(
        key="volume",
        path=deck.VOLUME,
        native_min_value=0,
        native_max_value=100,
        native_step=1,
        native_unit_of_measurement=PERCENTAGE,
        entity_registry_enabled_default=False,
    ),
    _tone("balance", deck.BALANCE),
    _tone("bass", deck.BASS),
    _tone("treble", deck.TREBLE),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DeckConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the numbers."""
    coordinator = entry.runtime_data
    settings = coordinator.data.settings
    async_add_entities(
        DeckNumber(coordinator, description.path, description)
        for description in NUMBERS
        if description.path in settings
    )
    async_add_entities(
        DeckBand(coordinator, band)
        for band in settings.get(deck.EQUALIZER_BANDS) or []
        if {"band", "value", "min", "max"} <= band.keys()
    )


class DeckNumber(DeckSettingEntity, NumberEntity):
    """A setting with a number."""

    _attr_mode = NumberMode.SLIDER

    @property
    def native_value(self) -> float | None:
        """Return the current value."""
        return self.raw

    async def async_set_native_value(self, value: float) -> None:
        """Change the setting."""
        await self.async_change(int(value) if self._path == deck.VOLUME else value)


class DeckBand(DeckSettingEntity, NumberEntity):
    """One band of the equalizer. The turntable takes them all at once."""

    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: DeckCoordinator, band: dict) -> None:
        """Initialize the band."""
        self._band = str(band["band"])
        super().__init__(
            coordinator,
            deck.EQUALIZER_BANDS,
            NumberEntityDescription(
                key=f"equalizer_{self._band}",
                native_min_value=band["min"],
                native_max_value=band["max"],
                native_step=band.get("step", 0.5),
                entity_registry_enabled_default=False,
            ),
        )
        self._attr_translation_key = "equalizer_band"
        self._attr_translation_placeholders = {"frequency": self._band}

    @property
    def native_value(self) -> float | None:
        """Return the current value."""
        for band in self.raw or []:
            if str(band.get("band")) == self._band:
                return band.get("value")
        return None

    async def async_set_native_value(self, value: float) -> None:
        """Change this band and keep the others."""
        await self.async_change(
            [
                {**band, "value": value}
                if str(band.get("band")) == self._band
                else dict(band)
                for band in self.raw or []
            ]
        )
