"""Config flow for Pro-Ject turntables."""

from __future__ import annotations

import logging
from typing import Any

import probatio

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .const import CONF_ACCESS, CONF_USERS, DEFAULT_ACCESS, DOMAIN, Access
from .coordinator import DeckConfigEntry
from .deck import Deck, DeckError, DeckInfo, NotADeckError

_LOGGER = logging.getLogger(__name__)

DATA_SCHEMA = probatio.Schema({probatio.Required(CONF_HOST): TextSelector()})


class DeckConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for a turntable."""

    VERSION = 1

    _host: str
    _name: str

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: DeckConfigEntry) -> DeckOptionsFlow:
        """Return the options flow."""
        return DeckOptionsFlow()

    async def _async_try(self, host: str, errors: dict[str, str]) -> DeckInfo | None:
        """Probe the turntable, or put the reason why not in errors."""
        try:
            return await Deck(async_get_clientsession(self.hass), host).async_identify()
        except NotADeckError as err:
            _LOGGER.debug("Not a turntable: %s", err)
            errors["base"] = "not_turntable"
        except DeckError as err:
            _LOGGER.debug("Cannot connect: %s", err)
            errors["base"] = "cannot_connect"
        return None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the address of the turntable."""
        errors: dict[str, str] = {}
        if user_input is not None and (
            info := await self._async_try(user_input[CONF_HOST], errors)
        ):
            await self.async_set_unique_id(
                format_mac(info.mac), raise_on_progress=False
            )
            self._abort_if_unique_id_configured(updates=user_input)
            return self.async_create_entry(title=info.name, data=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(DATA_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address of the turntable."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None and (
            info := await self._async_try(user_input[CONF_HOST], errors)
        ):
            await self.async_set_unique_id(format_mac(info.mac))
            self._abort_if_unique_id_mismatch()
            return self.async_update_reload_and_abort(entry, data_updates=user_input)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                DATA_SCHEMA, user_input or entry.data
            ),
            errors=errors,
        )

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Handle a turntable that was found, maybe at a new address."""
        self._host = discovery_info.host
        self._async_abort_entries_match({CONF_HOST: self._host})
        errors: dict[str, str] = {}
        info = await self._async_try(self._host, errors)
        if info is None:
            return self.async_abort(reason=errors["base"])
        await self.async_set_unique_id(format_mac(info.mac))
        self._abort_if_unique_id_configured(updates={CONF_HOST: self._host})
        self._name = info.name
        self.context["title_placeholders"] = {"name": self._name}
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm adding a turntable that was found."""
        if user_input is not None:
            return self.async_create_entry(
                title=self._name, data={CONF_HOST: self._host}
            )
        self._set_confirm_only()
        return self.async_show_form(
            step_id="confirm",
            description_placeholders={"name": self._name, "host": self._host},
        )


class DeckOptionsFlow(OptionsFlow):
    """Choose who may change settings. Only administrators get to see this."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask who may change settings."""
        if user_input is not None:
            return self.async_create_entry(
                data={
                    CONF_ACCESS: user_input[CONF_ACCESS],
                    CONF_USERS: user_input.get(CONF_USERS, []),
                }
            )
        users = [
            SelectOptionDict(value=user.id, label=user.name or user.id)
            for user in await self.hass.auth.async_get_users()
            if user.is_active and not user.system_generated and not user.is_admin
        ]
        options = self.config_entry.options
        known = {user["value"] for user in users}
        schema = probatio.Schema(
            {
                probatio.Required(
                    CONF_ACCESS, default=options.get(CONF_ACCESS, DEFAULT_ACCESS)
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=list(Access),
                        mode=SelectSelectorMode.LIST,
                        translation_key=CONF_ACCESS,
                    )
                ),
                probatio.Optional(
                    CONF_USERS,
                    default=[u for u in options.get(CONF_USERS, []) if u in known],
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=users, multiple=True, mode=SelectSelectorMode.LIST
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
