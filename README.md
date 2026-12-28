# Pro-Ject streaming turntables for Home Assistant (local)

Turn a Pro-Ject turntable with built-in Wi-Fi streaming on and off, and change its
settings, from Home Assistant. Everything stays on your own network: no account and
no cloud.

> **Early test version.** The automatic tests use a simulated turntable. See
> [Tested with](#tested-with) for what has been tried on a real one.

**[Read the manual](docs/manual.md)** for installation, daily use and help when there is no
sound.

This is a hobby project. It is not made or supported by Pro-Ject Audio Systems.

## What you get

| Entity | Who can use it |
| --- | --- |
| Power (on, or network standby) | everyone |
| Start streaming when a record plays | you decide |
| Auto standby, lossless audio, stream delay, second stream | you decide |

These are off by default, because it is not certain that they do something on every
model. Turn them on from the device page: volume, mute, balance, bass, treble, loudness,
equalizer, the speaker for automatic streaming, and the language of the turntable.

Network settings, firmware updates and the factory reset are left out on purpose. A
wrong tap there can make the turntable unreachable.

## Who may change settings

Open the integration and choose **Configure**. You can allow everyone, administrators
only (the default), or administrators and the users you select. Turning the turntable on
and off is always allowed.

- Automations may always change settings. Only administrators can create those.
- A script that a user starts runs in the name of that user.
- Other users still see the settings, but get a message when they try to change one.

**This is a safeguard for your household, not security.** The turntable itself has no
password. Anyone on your network can still use the Pro-Ject Control app or its web page.

## Installation

1. Add this repository as a custom repository of the type *Integration* in HACS (called
   Marketplace in recent versions of Home Assistant) and download it. Or copy
   `custom_components/pro_ject_turntable` to the `custom_components` folder of your
   configuration.
2. Restart Home Assistant.
3. The turntable is found by itself. If not, add **Pro-Ject Streaming Turntable** under
   *Settings > Devices & services* and enter its IP address.

You need Home Assistant 2026.10 or newer.

## Good to know

- The turntable reports changes itself, so a change made in the app shows up right away.
  Every 5 minutes everything is read once more, to be safe. If reporting does not work,
  values are read every 30 seconds.
- Settings that your model does not have are left out.
- The turntable is controlled with the same undocumented local interface as its own web
  page. A firmware update can break this.

## Tested with

| Model | Release | Tried |
| --- | --- | --- |
| T2 W | v0.7 | reading all values, power on and standby, changing settings, reported changes, and streaming a record to Sonos speakers, in a real Home Assistant |

Do you have another model? Please open an issue with the diagnostics file. It contains no
addresses, room names or user names.
