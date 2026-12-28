"""Client for the local web API of Pro-Ject streaming turntables.

The turntable runs StreamSDK. Its values live in a tree of paths, and every value
carries its own type: ``{"type": "bool_", "bool_": true}``.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from http import HTTPStatus
import json
from typing import Any

import aiohttp

POWER = "powermanager:target"
POWER_REQUEST = "powermanager:targetRequest"
SPEAKERS = "pst:mediaRendererList"

NAME = "settings:/deviceName"
MAC = "settings:/system/primaryMacAddress"
MANUFACTURER = "settings:/system/manufacturer"
VERSION = "settings:/releasetext"

AUTOPLAY = "settings:/pst/autoplay"
AUTOPLAY_SPEAKER = "settings:/pst/selectedRenderer"
SECOND_STREAM = "settings:/pst/secondaryStream"
LOSSLESS = "settings:/adchls/lossless"
LATENCY = "settings:/adchls/latency"
AUTO_STANDBY = "ui:/settings/powerManagement/idleTime"
LANGUAGE = "settings:/ui/language"
VOLUME = "player:volume"
MUTE = "settings:/mediaPlayer/mute"
BALANCE = "settings:/mediaPlayer/balance"
BASS = "settings:/mediaPlayer/bass"
TREBLE = "settings:/mediaPlayer/treble"
LOUDNESS = "settings:/mediaPlayer/loudness"
EQUALIZER = "settings:/mediaPlayer/equalizerOnOff"
EQUALIZER_BANDS = "settings:/mediaPlayer/equalizer"

SETTINGS = (
    AUTOPLAY,
    AUTOPLAY_SPEAKER,
    SECOND_STREAM,
    LOSSLESS,
    LATENCY,
    AUTO_STANDBY,
    LANGUAGE,
    VOLUME,
    MUTE,
    BALANCE,
    BASS,
    TREBLE,
    LOUDNESS,
    EQUALIZER,
    EQUALIZER_BANDS,
)

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=8)
# How long the turntable keeps a question for changes open, in seconds.
EVENT_WAIT = 50
EVENT_TIMEOUT = aiohttp.ClientTimeout(total=EVENT_WAIT + 10, connect=8)
MAX_PARALLEL = 3


class DeckError(Exception):
    """The turntable did not answer, or not in a way we understand."""


class DeckRefusedError(DeckError):
    """The turntable answered, but refused the request."""


class NotADeckError(DeckError):
    """Something else answered at this address."""


@dataclass(frozen=True)
class DeckInfo:
    """What does not change while the turntable is running."""

    mac: str
    name: str
    version: str | None


@dataclass(frozen=True)
class DeckData:
    """One reading of the turntable."""

    is_on: bool
    settings: dict[str, Any] = field(default_factory=dict)
    speakers: dict[str, str] = field(default_factory=dict)


def _unwrap(value: Any) -> Any:
    """Take the plain value out of its typed wrapper."""
    try:
        return value[value["type"]]
    except (KeyError, TypeError) as err:
        raise DeckError(f"Unexpected value: {value!r}") from err


def is_online(power: Any) -> bool:
    """Tell from the power target whether the turntable is on."""
    return isinstance(power, dict) and power.get("target") == "online"


class Deck:
    """A turntable on the local network."""

    def __init__(self, session: aiohttp.ClientSession, host: str) -> None:
        """Initialize the client."""
        self._session = session
        self._base = f"http://{f'[{host}]' if ':' in host else host}/api"
        self._slots = asyncio.Semaphore(MAX_PARALLEL)
        self._types: dict[str, str] = {}

    async def _request(self, method: str, call: str, **kwargs: Any) -> Any:
        async with self._slots:
            return await self._send(method, call, REQUEST_TIMEOUT, **kwargs)

    async def _send(
        self, method: str, call: str, timeout: aiohttp.ClientTimeout, **kwargs: Any
    ) -> Any:
        try:
            async with self._session.request(
                method, f"{self._base}/{call}", timeout=timeout, **kwargs
            ) as response:
                status, text = response.status, await response.text()
        except (aiohttp.ClientError, TimeoutError, UnicodeDecodeError) as err:
            raise DeckError(str(err) or type(err).__name__) from err
        try:
            answer = json.loads(text)
        except ValueError as err:
            raise NotADeckError(f"No JSON in the answer (HTTP {status})") from err
        if isinstance(answer, dict) and (error := answer.get("error")):
            message = error.get("message") if isinstance(error, dict) else error
            raise DeckRefusedError(str(message))
        if status != HTTPStatus.OK:
            raise DeckError(f"HTTP {status}")
        return answer

    async def async_get(self, path: str) -> Any:
        """Read one value."""
        answer = await self._request(
            "GET", "getData", params={"path": path, "roles": "value"}
        )
        if not isinstance(answer, list) or not answer:
            raise NotADeckError("Unexpected answer")
        value = _unwrap(answer[0])
        self._types[path] = answer[0]["type"]
        return value

    async def async_set(self, path: str, value: Any) -> None:
        """Write one value, in the type that was read before."""
        if (kind := self._types.get(path)) is None:
            await self.async_get(path)
            kind = self._types[path]
        await self._post(path, "value", {"type": kind, kind: value})

    async def _post(self, path: str, role: str, value: Any) -> None:
        await self._request(
            "POST", "setData", json={"path": path, "role": role, "value": value}
        )

    async def async_identify(self) -> DeckInfo:
        """Check that this is a Pro-Ject turntable and tell which one."""
        try:
            manufacturer = await self.async_get(MANUFACTURER)
            mac = await self.async_get(MAC)
            name = await self.async_get(NAME)
            await self.async_get(AUTOPLAY)
        except DeckRefusedError as err:
            raise NotADeckError(str(err)) from err
        if "pro-ject" not in str(manufacturer).lower() or not mac:
            raise NotADeckError(f"Made by {manufacturer}")
        try:
            version = str(await self.async_get(VERSION))
        except DeckError:
            version = None
        return DeckInfo(mac=str(mac), name=str(name), version=version)

    async def async_read(self) -> DeckData:
        """Read everything. Settings a model does not have are left out."""
        power = await self.async_get(POWER)

        async def setting(path: str) -> tuple[str, Any] | None:
            try:
                return path, await self.async_get(path)
            except DeckRefusedError:
                return None

        found = await asyncio.gather(*(setting(path) for path in SETTINGS))
        return DeckData(
            is_on=is_online(power),
            settings=dict(item for item in found if item is not None),
            speakers=await self._async_speakers(),
        )

    async def async_subscribe(self) -> str:
        """Ask the turntable to keep track of changes. Returns the queue to read."""
        queue = await self._request(
            "POST",
            "event/modifyQueue",
            json={
                "queueId": "",
                "subscribe": [
                    {"path": path, "type": "itemWithValue"}
                    for path in (POWER, *SETTINGS)
                ],
                "unsubscribe": [],
            },
        )
        if not isinstance(queue, str) or not queue:
            raise DeckError("No event queue")
        return queue

    async def async_changes(self, queue: str) -> dict[str, Any]:
        """Wait for changes. Returns new values by path, or nothing."""
        # Not through the slots: this one stays open.
        events = await self._send(
            "GET",
            "event/pollQueue",
            EVENT_TIMEOUT,
            params={"queueId": queue, "timeout": str(EVENT_WAIT)},
        )
        if not isinstance(events, list):
            raise DeckError("Unexpected events")
        changes = {}
        for event in events:
            if not isinstance(event, dict) or event.get("itemType") != "update":
                continue
            changes[event.get("path")] = _unwrap(event.get("itemValue"))
        return changes

    async def _async_speakers(self) -> dict[str, str]:
        """Return the speakers the turntable found, by id."""
        try:
            answer = await self._request(
                "GET",
                "getRows",
                params={
                    "path": SPEAKERS,
                    "roles": "@all",
                    "from": "0",
                    "to": "50",
                },
            )
        except DeckRefusedError:
            return {}
        rows = answer.get("rows") if isinstance(answer, dict) else None
        return {
            row["id"]: str(row.get("title") or row["id"])
            for row in rows or []
            if isinstance(row, dict) and row.get("id")
        }

    async def async_set_power(self, on: bool) -> None:
        """Wake the turntable, or put it in network standby."""
        await self._post(
            POWER_REQUEST,
            "activate",
            {
                "target": "online" if on else "networkStandby",
                "reason": "userActivity",
            },
        )
