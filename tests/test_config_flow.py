"""Test the config flow."""

from ipaddress import ip_address

import pytest

from custom_components.pro_ject_turntable.const import DOMAIN
from homeassistant.config_entries import SOURCE_USER, SOURCE_ZEROCONF
from homeassistant.const import CONF_HOST
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .conftest import HOST, UNIQUE_ID

FOUND = ZeroconfServiceInfo(
    ip_address=ip_address(HOST),
    ip_addresses=[ip_address(HOST)],
    port=80,
    hostname="stream1955pst-020000abcdef.local.",
    type="_sues800device._tcp.local.",
    name="stream1955pst-0000._sues800device._tcp.local.",
    properties={"name": "Pro-Ject-abcdef", "manufacturer": "Pro-Ject"},
)


async def _start(hass, source=SOURCE_USER, data=None):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": source}, data=data
    )


async def test_user(hass, turntable) -> None:
    """The normal way, without changing anything on the turntable."""
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Pro-Ject-abcdef"
    assert result["result"].unique_id == UNIQUE_ID
    await hass.async_block_till_done()
    assert not turntable.writes


def _other_brand(fake) -> None:
    fake.values["settings:/system/manufacturer"]["string_"] = "Other"


def _no_streaming(fake) -> None:
    del fake.values["settings:/pst/autoplay"]


@pytest.mark.parametrize(
    ("change", "error"),
    [
        (lambda fake: setattr(fake, "error", TimeoutError()), "cannot_connect"),
        (lambda fake: setattr(fake, "html", True), "not_turntable"),
        (_other_brand, "not_turntable"),
        (_no_streaming, "not_turntable"),
    ],
)
async def test_errors(hass, turntable, change, error) -> None:
    """Explain what is wrong, in the form and when it was found by itself."""
    change(turntable)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST}
    )
    assert result["errors"] == {"base": error}
    result = await _start(hass, SOURCE_ZEROCONF, FOUND)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, error)


async def test_found_by_itself(hass) -> None:
    """A new turntable only has to be confirmed."""
    result = await _start(hass, SOURCE_ZEROCONF, FOUND)
    assert result["step_id"] == "confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_HOST: HOST}


async def test_new_address(hass, entry) -> None:
    """A known turntable at a new address is updated, not added again."""
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, data={CONF_HOST: "192.0.2.99"})
    result = await _start(hass, SOURCE_ZEROCONF, FOUND)
    assert result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == HOST


async def test_reconfigure(hass, entry, turntable) -> None:
    """The address can be changed, but not to another turntable."""
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    turntable.values["settings:/system/primaryMacAddress"]["string_"] = (
        "02:00:00:00:00:01"
    )
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST}
    )
    assert result["reason"] == "unique_id_mismatch"
