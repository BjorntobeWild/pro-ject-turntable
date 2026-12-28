"""Data update coordinator for Pro-Ject turntables."""

from __future__ import annotations

import asyncio
from dataclasses import replace
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, PUSH_RETRY, SCAN_INTERVAL, SCAN_INTERVAL_PUSH
from .deck import POWER, Deck, DeckData, DeckError, DeckInfo, is_online

_LOGGER = logging.getLogger(__name__)

type DeckConfigEntry = ConfigEntry[DeckCoordinator]


class DeckCoordinator(DataUpdateCoordinator[DeckData]):
    """Listen to the turntable, and read everything now and then."""

    config_entry: DeckConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: DeckConfigEntry, deck: Deck, info: DeckInfo
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=SCAN_INTERVAL,
        )
        self.deck = deck
        self.info = info
        self._changes: dict[str, Any] = {}

    async def _async_update_data(self) -> DeckData:
        """Read all values."""
        self._changes = {}
        try:
            data = await self.deck.async_read()
        except DeckError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err

        # A change that came in while reading is newer than what was read.
        return self._merge(data, self._changes)

    @staticmethod
    def _merge(data: DeckData, changes: dict[str, Any]) -> DeckData:
        """Put changes over a reading. Settings the model does not have stay out."""
        return replace(
            data,
            is_on=is_online(changes[POWER]) if POWER in changes else data.is_on,
            settings={
                path: changes.get(path, value) for path, value in data.settings.items()
            },
        )

    async def async_listen(self) -> None:
        """Show changes right away. Without this, reading now and then goes on."""
        while True:
            try:
                queue = await self.deck.async_subscribe()
                self.update_interval = SCAN_INTERVAL_PUSH
                # Catch what changed before the turntable kept track of it.
                await self.async_refresh()
                while True:
                    if changes := await self.deck.async_changes(queue):
                        self._changes.update(changes)
                        self.async_set_updated_data(self._merge(self.data, changes))
            except DeckError as err:
                _LOGGER.debug("Not listening to the turntable: %s", err)
            if self.update_interval != SCAN_INTERVAL:
                self.update_interval = SCAN_INTERVAL
                await self.async_refresh()
            await asyncio.sleep(PUSH_RETRY)

    async def async_set_power(self, on: bool) -> None:
        """Turn the turntable on or off and show it right away."""
        try:
            await self.deck.async_set_power(on)
        except DeckError as err:
            raise self._write_failed(err) from err
        self.async_set_updated_data(replace(self.data, is_on=on))

    async def async_set(self, path: str, value: Any) -> None:
        """Change a setting and show it right away."""
        try:
            await self.deck.async_set(path, value)
        except DeckError as err:
            raise self._write_failed(err) from err
        settings = {**self.data.settings, path: value}
        self.async_set_updated_data(replace(self.data, settings=settings))

    @staticmethod
    def _write_failed(err: DeckError) -> HomeAssistantError:
        return HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="write_failed",
            translation_placeholders={"error": str(err)},
        )
