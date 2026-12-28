"""Test who may change settings."""

import asyncio

import pytest

from custom_components.pro_ject_turntable.const import (
    CONF_ACCESS,
    CONF_USERS,
    DOMAIN,
)
from homeassistant.const import ATTR_ENTITY_ID as ID
from homeassistant.core import Context
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from .conftest import UNIQUE_ID, setup


async def _people(hass) -> dict[str, str | None]:
    admin = await hass.auth.async_create_user("Admin", group_ids=["system-admin"])
    friend = await hass.auth.async_create_user("Friend", group_ids=["system-users"])
    guest = await hass.auth.async_create_user("Guest", group_ids=["system-users"])
    return {
        "admin": admin.id,
        "friend": friend.id,
        "guest": guest.id,
        "automation": None,
    }


def _switch(hass, key: str) -> str:
    return er.async_get(hass).async_get_entity_id(
        "switch", DOMAIN, f"{UNIQUE_ID}_{key}"
    )


async def _turn_on(hass, key: str, user_id: str | None) -> None:
    await hass.services.async_call(
        "switch",
        "turn_on",
        {ID: _switch(hass, key)},
        blocking=True,
        context=Context(user_id=user_id),
    )


@pytest.mark.parametrize(
    ("access", "allowed"),
    [
        (None, {"admin", "automation"}),
        ("admins", {"admin", "automation"}),
        ("selected", {"admin", "automation", "friend"}),
        ("everyone", {"admin", "automation", "friend", "guest"}),
    ],
)
async def test_who_may_change(hass, entry, turntable, access, allowed) -> None:
    """Only the right people change settings, but everyone uses the power switch."""
    people = await _people(hass)
    options = {} if access is None else {CONF_ACCESS: access}
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        entry, options={**options, CONF_USERS: [people["friend"]]}
    )
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    for name, user_id in people.items():
        turntable.writes.clear()
        if name in allowed:
            await _turn_on(hass, "autoplay", user_id)
            assert len(turntable.writes) == 1, name
        else:
            with pytest.raises(ServiceValidationError) as err:
                await _turn_on(hass, "autoplay", user_id)
            assert err.value.translation_key == "not_allowed"
            assert not turntable.writes, name
        turntable.writes.clear()
        await _turn_on(hass, "power", user_id)
        assert len(turntable.writes) == 1, name


async def test_every_setting_is_guarded(hass, entry, turntable, everything) -> None:
    """No setting is left open, whatever its type."""
    people = await _people(hass)
    await setup(hass, entry)
    actions = {
        "switch": ("turn_on", {}),
        "number": ("set_value", {"value": 1}),
        "select": ("select_option", None),
    }
    tried = 0
    for item in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        if item.unique_id == f"{UNIQUE_ID}_power":
            continue
        service, data = actions[item.domain]
        if data is None:
            data = {"option": hass.states.get(item.entity_id).attributes["options"][0]}
        with pytest.raises(ServiceValidationError) as err:
            await hass.services.async_call(
                item.domain,
                service,
                {ID: item.entity_id, **data},
                blocking=True,
                context=Context(user_id=people["guest"]),
            )
        assert err.value.translation_key == "not_allowed", item.entity_id
        tried += 1
    assert tried == 17
    assert not turntable.writes


async def test_at_the_same_time(hass, entry, turntable) -> None:
    """A guest does not get in on the name of an administrator."""
    people = await _people(hass)
    await setup(hass, entry)
    order = ["admin", "guest", "admin", "guest"]
    results = await asyncio.gather(
        *(_turn_on(hass, "autoplay", people[name]) for name in order),
        return_exceptions=True,
    )
    refused = [isinstance(result, ServiceValidationError) for result in results]
    assert refused == [False, True, False, True]
    assert len(turntable.writes) == 2


async def test_script_runs_as_the_user(hass, entry, turntable) -> None:
    """A script is no way around it."""
    people = await _people(hass)
    await setup(hass, entry)
    action = {
        "action": "switch.turn_on",
        "target": {"entity_id": _switch(hass, "autoplay")},
    }
    assert await async_setup_component(
        hass, "script", {"script": {"trick": {"sequence": [action]}}}
    )
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "script",
            "trick",
            {},
            blocking=True,
            context=Context(user_id=people["guest"]),
        )
    assert not turntable.writes


async def test_message_for_the_user(
    hass, entry, turntable, hass_ws_client, hass_read_only_access_token
) -> None:
    """The dashboard shows a readable reason."""
    await setup(hass, entry)
    user = hass.auth.async_validate_access_token(hass_read_only_access_token).user
    await hass.auth.async_update_user(user, group_ids=["system-users"])
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id(
        {
            "type": "call_service",
            "domain": "switch",
            "service": "turn_on",
            "target": {"entity_id": _switch(hass, "autoplay")},
        }
    )
    answer = await client.receive_json()
    assert not answer["success"]
    assert "not allowed to change the settings" in answer["error"]["message"]
    assert not turntable.writes


async def test_options(hass, entry, turntable) -> None:
    """Choose people by name; it works right away."""
    people = await _people(hass)
    await setup(hass, entry)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    field = next(k for k in result["data_schema"].schema if k == CONF_USERS)
    offered = result["data_schema"].schema[field].config["options"]
    assert {user["label"] for user in offered} == {"Friend", "Guest"}
    with pytest.raises(ServiceValidationError):
        await _turn_on(hass, "autoplay", people["friend"])
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_ACCESS: "selected", CONF_USERS: [people["friend"]]},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await _turn_on(hass, "autoplay", people["friend"])
    with pytest.raises(ServiceValidationError):
        await _turn_on(hass, "autoplay", people["guest"])
