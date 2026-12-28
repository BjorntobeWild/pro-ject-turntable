"""Decide who may change settings."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from .const import CONF_ACCESS, CONF_USERS, DEFAULT_ACCESS, DOMAIN, Access


async def async_check_access(
    hass: HomeAssistant, options: Mapping[str, Any], context: Context | None
) -> None:
    """Raise unless the user behind the context may change settings.

    Automations have no user. Only administrators can make those, so they may.
    A script that a user starts runs in the name of that user.
    """
    access = options.get(CONF_ACCESS, DEFAULT_ACCESS)
    if access == Access.EVERYONE or context is None or context.user_id is None:
        return
    user = await hass.auth.async_get_user(context.user_id)
    if user is not None and user.is_active:
        if user.is_admin:
            return
        if access == Access.SELECTED and user.id in options.get(CONF_USERS, []):
            return
    raise ServiceValidationError(
        translation_domain=DOMAIN, translation_key="not_allowed"
    )
