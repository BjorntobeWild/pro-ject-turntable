"""Test the entities, errors and diagnostics."""

import asyncio
import json
from pathlib import Path

import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.pro_ject_turntable.const import (
    DOMAIN,
    SCAN_INTERVAL,
    SCAN_INTERVAL_PUSH,
)
from custom_components.pro_ject_turntable.diagnostics import (
    async_get_config_entry_diagnostics,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID as ID
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

from .conftest import HOST, MAC, SPEAKER, UNIQUE_ID, setup

PRE = "pro_ject_abcdef"


async def _tick(hass) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + SCAN_INTERVAL * 1.5)
    await _settle(hass)


async def _settle(hass) -> None:
    # The listener never finishes, so do not wait for background tasks.
    for _ in range(20):
        await asyncio.sleep(0.002)
        await hass.async_block_till_done()


def _power(target: str) -> dict:
    return {"type": "powerTarget", "powerTarget": {"target": target}}


def _entity(hass, domain: str, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        domain, DOMAIN, f"{UNIQUE_ID}_{key}"
    )
    assert entity_id, key
    return entity_id


async def test_setup_reads_only(hass, entry, turntable) -> None:
    """Setting up changes nothing on the turntable."""
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    assert not turntable.writes
    assert hass.states.get(_entity(hass, "switch", "power")).state == "on"
    assert hass.states.get(_entity(hass, "select", "auto_standby")).state == "off"
    assert hass.states.get(_entity(hass, "select", "latency")).state == "medium"
    assert hass.states.get(_entity(hass, "number", "volume")) is None
    [device] = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert device.identifiers == {(DOMAIN, UNIQUE_ID)}
    assert (device.name, device.sw_version) == ("Pro-Ject-abcdef", "v0.7")
    assert device.configuration_url == f"http://{HOST}/"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_power(hass, entry, turntable) -> None:
    """Off is network standby, and changes from the app show up."""
    await setup(hass, entry)
    power = _entity(hass, "switch", "power")
    for service, target, state in (
        ("turn_off", "networkStandby", "off"),
        ("turn_on", "online", "on"),
    ):
        await hass.services.async_call("switch", service, {ID: power}, blocking=True)
        assert turntable.power == target
        assert hass.states.get(power).state == state
    turntable.power = "networkStandby"
    await _tick(hass)
    assert hass.states.get(power).state == "off"


@pytest.mark.usefixtures("everything")
@pytest.mark.parametrize(
    ("domain", "key", "service", "data", "path", "value", "state"),
    [
        (
            "switch",
            "autoplay",
            "turn_on",
            {},
            "settings:/pst/autoplay",
            {"type": "bool_", "bool_": True},
            "on",
        ),
        (
            "switch",
            "equalizer",
            "turn_off",
            {},
            "settings:/mediaPlayer/equalizerOnOff",
            {"type": "bool_", "bool_": False},
            "off",
        ),
        (
            "select",
            "auto_standby",
            "select_option",
            {"option": "20_minutes"},
            "ui:/settings/powerManagement/idleTime",
            {"type": "i32_", "i32_": 1200},
            "20_minutes",
        ),
        (
            "select",
            "latency",
            "select_option",
            {"option": "low"},
            "settings:/adchls/latency",
            {"type": "adchlsLatency", "adchlsLatency": "min"},
            "low",
        ),
        (
            "select",
            "autoplay_speaker",
            "select_option",
            {"option": "Living room"},
            "settings:/pst/selectedRenderer",
            {"type": "string_", "string_": SPEAKER},
            "Living room",
        ),
        (
            "number",
            "volume",
            "set_value",
            {"value": 25},
            "player:volume",
            {"type": "i32_", "i32_": 25},
            "25",
        ),
        (
            "number",
            "bass",
            "set_value",
            {"value": -1.5},
            "settings:/mediaPlayer/bass",
            {"type": "double_", "double_": -1.5},
            "-1.5",
        ),
    ],
)
async def test_settings(
    hass, entry, turntable, domain, key, service, data, path, value, state
) -> None:
    """Every kind of setting is written in its own type, and read back."""
    await setup(hass, entry)
    entity_id = _entity(hass, domain, key)
    await hass.services.async_call(
        domain, service, {ID: entity_id, **data}, blocking=True
    )
    assert turntable.writes == [{"path": path, "role": "value", "value": value}]
    assert hass.states.get(entity_id).state == state
    await _tick(hass)
    assert hass.states.get(entity_id).state == state


@pytest.mark.usefixtures("everything")
async def test_equalizer_keeps_other_bands(hass, entry, turntable) -> None:
    """Changing one band leaves the others alone."""
    await setup(hass, entry)
    for band, value in (("60", 3), ("1000", -2)):
        await hass.services.async_call(
            "number",
            "set_value",
            {ID: _entity(hass, "number", f"equalizer_{band}"), "value": value},
            blocking=True,
        )
    bands = turntable.values["settings:/mediaPlayer/equalizer"]["eqBandList"]
    assert [band["value"] for band in bands] == [3, 0, -2]
    assert all(band["max"] == 6 for band in bands)


@pytest.mark.usefixtures("everything")
async def test_speaker_that_is_gone(hass, entry, turntable) -> None:
    """A speaker without power stays chosen."""
    turntable.values["settings:/pst/selectedRenderer"]["string_"] = SPEAKER
    turntable.speakers = []
    await setup(hass, entry)
    state = hass.states.get(_entity(hass, "select", "autoplay_speaker"))
    assert state.state == SPEAKER
    assert state.attributes["options"] == ["none", SPEAKER]


async def test_missing_setting(hass, entry, turntable) -> None:
    """A model without a setting works without it."""
    del turntable.values["settings:/adchls/lossless"]
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    registry = er.async_get(hass)
    assert not registry.async_get_entity_id("switch", DOMAIN, f"{UNIQUE_ID}_lossless")


async def test_unplugged_and_back(hass, entry, turntable) -> None:
    """Without power it is unavailable, and it comes back by itself."""
    await setup(hass, entry)
    power = _entity(hass, "switch", "power")
    turntable.error = TimeoutError()
    await _tick(hass)
    assert hass.states.get(power).state == "unavailable"
    turntable.error = None
    await _tick(hass)
    assert hass.states.get(power).state == "on"


async def test_write_fails(hass, entry, turntable) -> None:
    """A failed change is reported and not shown as done."""
    await setup(hass, entry)
    power = _entity(hass, "switch", "power")
    turntable.error = TimeoutError()
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call("switch", "turn_off", {ID: power}, blocking=True)
    assert err.value.translation_key == "write_failed"
    assert hass.states.get(power).state == "on"


async def test_changes_show_right_away(hass, entry, turntable) -> None:
    """The turntable reports changes, so nothing has to be read for them."""
    turntable.push = True
    await setup(hass, entry)
    await _settle(hass)
    assert entry.runtime_data.update_interval == SCAN_INTERVAL_PUSH
    assert "powermanager:target" in turntable.subscribed
    power, autoplay = _entity(hass, "switch", "power"), "settings:/pst/autoplay"
    for target, state in (("networkStandby", "off"), ("online", "on")):
        turntable.change("powermanager:target", _power(target))
        await _settle(hass)
        assert hass.states.get(power).state == state
    turntable.change(autoplay, {"type": "bool_", "bool_": True})
    turntable.events.put_nowait([])
    await _settle(hass)
    assert hass.states.get(_entity(hass, "switch", "autoplay")).state == "on"
    assert not turntable.writes
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_listening_recovers(hass, entry, turntable, monkeypatch) -> None:
    """A lost queue means reading more often, until listening works again."""
    monkeypatch.setattr(
        "custom_components.pro_ject_turntable.coordinator.PUSH_RETRY", 1.5
    )
    turntable.push = True
    await setup(hass, entry)
    await _settle(hass)
    turntable.power = "networkStandby"  # Missed: not reported.
    turntable.events.put_nowait(TimeoutError())
    await _settle(hass)
    assert entry.runtime_data.update_interval == SCAN_INTERVAL
    assert hass.states.get(_entity(hass, "switch", "power")).state == "off"
    await asyncio.sleep(1.6)
    await _settle(hass)
    assert turntable.queues == 2
    assert entry.runtime_data.update_interval == SCAN_INTERVAL_PUSH


async def test_change_while_reading(hass, entry, turntable) -> None:
    """A reported change is not overwritten by an older reading."""
    turntable.push = True
    await setup(hass, entry)
    await _settle(hass)
    coordinator = entry.runtime_data
    read = coordinator.deck.async_read

    async def slow_read():
        data = await read()
        turntable.change("powermanager:target", _power("networkStandby"))
        await asyncio.sleep(0.05)
        return data

    coordinator.deck.async_read = slow_read
    await coordinator.async_refresh()
    assert hass.states.get(_entity(hass, "switch", "power")).state == "off"


async def test_without_events(hass, entry, turntable) -> None:
    """A model that does not report changes is read every 30 seconds."""
    await setup(hass, entry)
    await _settle(hass)
    assert entry.runtime_data.update_interval == SCAN_INTERVAL
    turntable.power = "networkStandby"
    await _tick(hass)
    assert hass.states.get(_entity(hass, "switch", "power")).state == "off"


@pytest.mark.parametrize(
    ("change", "state"),
    [
        (lambda fake: setattr(fake, "error", TimeoutError()), "setup_retry"),
        (lambda fake: setattr(fake, "html", True), "setup_error"),
        (
            lambda fake: fake.values.update(
                {
                    "settings:/system/primaryMacAddress": {
                        "type": "string_",
                        "string_": "02:00:00:00:00:01",
                    }
                }
            ),
            "setup_error",
        ),
    ],
)
async def test_setup_problems(hass, entry, turntable, change, state) -> None:
    """Try again when it is away, stop when it is something else."""
    change(turntable)
    await setup(hass, entry)
    assert entry.state.value == state


async def test_diagnostics_are_private(hass, entry, turntable) -> None:
    """Diagnostics do not tell where the turntable is or who uses it."""
    turntable.values["settings:/pst/selectedRenderer"]["string_"] = SPEAKER
    await setup(hass, entry)
    text = json.dumps(await async_get_config_entry_diagnostics(hass, entry))
    for secret in (HOST, MAC, UNIQUE_ID, SPEAKER, "Living room", "Pro-Ject-abcdef"):
        assert secret not in text
    assert '"speakers_found": 1' in text


def test_translations_match() -> None:
    """All languages have the same keys and placeholders."""
    folder = Path(__file__).parents[1] / "custom_components" / DOMAIN / "translations"

    def keys(value, path=""):
        if isinstance(value, dict):
            return {k for n, v in value.items() for k in keys(v, f"{path}/{n}")}
        return {(path, tuple(sorted(p for p in PLACEHOLDERS if p in value)))}

    found = [
        keys(json.loads(file.read_text(encoding="utf-8")))
        for file in sorted(folder.glob("*.json"))
    ]
    assert len(found) == 3
    assert found[0] == found[1] == found[2]


PLACEHOLDERS = ("{name}", "{host}", "{error}", "{frequency}")
