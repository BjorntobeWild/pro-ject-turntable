"""Selects for Pro-Ject turntables."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import deck
from .coordinator import DeckConfigEntry
from .entity import DeckSettingEntity

PARALLEL_UPDATES = 1
NO_SPEAKER = "none"


@dataclass(frozen=True, kw_only=True)
class DeckSelectDescription(SelectEntityDescription):
    """Describe a setting with fixed choices."""

    path: str
    values: dict[str, Any]


SELECTS = (
    DeckSelectDescription(
        key="auto_standby",
        path=deck.AUTO_STANDBY,
        values={
            "off": 0,
            "5_minutes": 300,
            "10_minutes": 600,
            "20_minutes": 1200,
            "30_minutes": 1800,
        },
    ),
    DeckSelectDescription(
        key="latency",
        path=deck.LATENCY,
        values={"low": "min", "medium": "med", "high": "high"},
    ),
    DeckSelectDescription(
        key="language",
        path=deck.LANGUAGE,
        values={"english": "en_US", "german": "de_DE"},
        entity_registry_enabled_default=False,
    ),
)
SPEAKER = SelectEntityDescription(
    key="autoplay_speaker", entity_registry_enabled_default=False
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DeckConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the selects."""
    coordinator = entry.runtime_data
    settings = coordinator.data.settings
    async_add_entities(
        DeckSelect(coordinator, description.path, description)
        for description in SELECTS
        if description.path in settings
    )
    if deck.AUTOPLAY_SPEAKER in settings:
        async_add_entities([DeckSpeaker(coordinator, deck.AUTOPLAY_SPEAKER, SPEAKER)])


class DeckSelect(DeckSettingEntity, SelectEntity):
    """A setting with fixed choices."""

    entity_description: DeckSelectDescription

    @property
    def options(self) -> list[str]:
        """Return the choices."""
        return list(self.entity_description.values)

    @property
    def current_option(self) -> str | None:
        """Return the current choice, if we know it."""
        for option, value in self.entity_description.values.items():
            if value == self.raw:
                return option
        return None

    async def async_select_option(self, option: str) -> None:
        """Change the setting."""
        await self.async_change(self.entity_description.values[option])


class DeckSpeaker(DeckSettingEntity, SelectEntity):
    """The speaker that starts by itself when a record plays."""

    def _names(self) -> dict[str, str]:
        """Return the speakers by a name that is unique."""
        speakers = dict(self.coordinator.data.speakers)
        if self.raw and self.raw not in speakers:
            # Chosen before, but not on the network now.
            speakers[self.raw] = self.raw
        names = {NO_SPEAKER: ""}
        for speaker_id, title in speakers.items():
            names[title if title not in names else f"{title} ({speaker_id})"] = (
                speaker_id
            )
        return names

    @property
    def options(self) -> list[str]:
        """Return the speakers that can be chosen."""
        return list(self._names())

    @property
    def current_option(self) -> str | None:
        """Return the chosen speaker."""
        for name, speaker_id in self._names().items():
            if speaker_id == (self.raw or ""):
                return name
        return None

    async def async_select_option(self, option: str) -> None:
        """Choose a speaker."""
        await self.async_change(self._names()[option])
