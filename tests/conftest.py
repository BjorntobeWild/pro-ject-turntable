"""Fixtures: a simulated turntable that behaves like the web API of a T2 W."""

import asyncio
from collections.abc import Generator
import json
import re
from typing import Any
from unittest.mock import PropertyMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)

from custom_components.pro_ject_turntable.const import DOMAIN
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

HOST = "192.0.2.20"
MAC = "02:00:00:AB:CD:EF"
UNIQUE_ID = "02:00:00:ab:cd:ef"
SPEAKER = "uuid:RINCON_000000000001_MR"


def _bool(value: bool) -> dict[str, Any]:
    return {"type": "bool_", "bool_": value}


def _text(value: str) -> dict[str, Any]:
    return {"type": "string_", "string_": value}


def _int(value: int) -> dict[str, Any]:
    return {"type": "i32_", "i32_": value}


def _double(value: float) -> dict[str, Any]:
    return {"type": "double_", "double_": value}


class FakeDeck:
    """The turntable: a tree of typed values."""

    def __init__(self) -> None:
        """Start with the values of a T2 W."""
        self.power = "online"
        self.error: Exception | None = None
        self.html = False
        self.push = False
        self.queues = 0
        self.subscribed: list[str] = []
        self.events: asyncio.Queue[Any] = asyncio.Queue()
        self.writes: list[dict[str, Any]] = []
        self.speakers = [
            {"id": SPEAKER, "title": "Living room", "type": "pstMediaRenderer"}
        ]
        media = "settings:/mediaPlayer"
        self.values: dict[str, dict[str, Any]] = {
            "settings:/deviceName": _text("Pro-Ject-abcdef"),
            "settings:/system/primaryMacAddress": _text(MAC),
            "settings:/system/manufacturer": _text("Pro-Ject"),
            "settings:/releasetext": _text("v0.7"),
            "settings:/pst/autoplay": _bool(False),
            "settings:/pst/selectedRenderer": _text(""),
            "settings:/pst/secondaryStream": _bool(False),
            "settings:/adchls/lossless": _bool(False),
            "settings:/adchls/latency": {
                "type": "adchlsLatency",
                "adchlsLatency": "med",
            },
            "ui:/settings/powerManagement/idleTime": _int(0),
            "settings:/ui/language": _text("en_US"),
            "player:volume": _int(40),
            f"{media}/mute": _bool(False),
            f"{media}/balance": _double(0),
            f"{media}/bass": _double(0),
            f"{media}/treble": _double(0),
            f"{media}/loudness": _bool(False),
            f"{media}/equalizerOnOff": _bool(True),
            f"{media}/equalizer": {
                "type": "eqBandList",
                "eqBandList": [
                    {"band": band, "step": 0.5, "value": 0, "min": -6, "max": 6}
                    for band in ("60", "250", "1000")
                ],
            },
        }

    def change(self, path: str, value: dict[str, Any]) -> None:
        """Change something in the app, and report it."""
        if path == "powermanager:target":
            self.power = value["powerTarget"]["target"]
        else:
            self.values[path] = value
        self.events.put_nowait(
            [{"path": path, "itemValue": value, "itemType": "update", "rowsEvents": []}]
        )

    async def _event_call(self, call: str, url: Any, body: Any) -> tuple[Any, int]:
        if not self.push:
            return {"error": {"message": "No events"}}, 500
        if call == "modifyQueue":
            assert body["queueId"] == ""
            assert {item["type"] for item in body["subscribe"]} == {"itemWithValue"}
            self.subscribed = [item["path"] for item in body["subscribe"]]
            self.queues += 1
            return f"{{queue-{self.queues}}}", 200
        assert url.query["queueId"] == f"{{queue-{self.queues}}}"
        answer = await self.events.get()
        if isinstance(answer, Exception):
            raise answer
        return answer, 200

    def _answer(self, call: str, path: str, body: Any) -> Any:
        if call == "getData":
            if path == "powermanager:target":
                target = {"target": self.power, "reason": "userActivity"}
                return [{"type": "powerTarget", "powerTarget": target}]
            return [self.values[path]]
        if call == "getRows":
            assert path == "pst:mediaRendererList"
            return {"rows": self.speakers, "rowsCount": len(self.speakers)}
        self.writes.append(body)
        value = body["value"]
        if path == "powermanager:targetRequest":
            assert body["role"] == "activate"
            assert value["reason"] == "userActivity"
            assert value["target"] in ("online", "networkStandby")
            self.power = value["target"]
        else:
            assert body["role"] == "value"
            assert value["type"] == self.values[path]["type"]
            assert set(value) == {"type", value["type"]}
            self.values[path] = value
        return None

    async def handle(self, method: str, url: Any, data: Any) -> Any:
        """Answer a request."""
        if self.error:
            raise self.error
        if self.html:
            return AiohttpClientMockResponse(method, url, text="<html></html>")
        body = json.loads(data) if isinstance(data, str | bytes) else data
        call = url.path.rsplit("/", 1)[1]
        if "/event/" in url.path:
            answer, status = await self._event_call(call, url, body)
            return AiohttpClientMockResponse(
                method, url, status=status, text=json.dumps(answer)
            )
        path = body["path"] if call == "setData" else url.query["path"]
        try:
            answer, status = self._answer(call, path, body), 200
        except KeyError:
            answer = {"error": {"title": "Error", "message": f"No node at '{path}'"}}
            status = 500
        return AiohttpClientMockResponse(
            method, url, status=status, text=json.dumps(answer)
        )


@pytest.fixture(autouse=True)
def auto_enable(enable_custom_integrations: None) -> None:
    """Load the integration from this repository."""


@pytest.fixture(autouse=True)
def turntable(aioclient_mock: AiohttpClientMocker) -> Generator[FakeDeck]:
    """Put the simulated turntable on the network."""
    fake = FakeDeck()
    api = re.compile(rf"^http://{re.escape(HOST)}/api/")
    aioclient_mock.get(api, side_effect=fake.handle)
    aioclient_mock.post(api, side_effect=fake.handle)
    yield fake


@pytest.fixture
def everything() -> Generator[None]:
    """Turn on the entities that are off by default."""
    with patch(
        "homeassistant.helpers.entity.Entity.entity_registry_enabled_default",
        PropertyMock(return_value=True),
    ):
        yield


@pytest.fixture
def entry() -> MockConfigEntry:
    """Return a config entry for the turntable."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Pro-Ject-abcdef",
        unique_id=UNIQUE_ID,
        data={CONF_HOST: HOST},
    )


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Set up the integration."""
    assert await async_setup_component(hass, "homeassistant", {})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
