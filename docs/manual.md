# Manual: Pro-Ject streaming turntables in Home Assistant

This manual is for the integration **Pro-Ject Streaming Turntable (local)**, version 0.2.0.
It was written with a T2 W (release v0.7) and Sonos speakers. Other models and speakers
may behave differently.

- [Before you start](#before-you-start)
- [Install](#install)
- [Choose who may change settings](#choose-who-may-change-settings)
- [What every control does](#what-every-control-does)
- [Play a record](#play-a-record)
- [Start the music when the turntable is switched on](#start-the-music-when-the-turntable-is-switched-on)
- [Use more than one speaker](#use-more-than-one-speaker)
- [When there is no sound](#when-there-is-no-sound)
- [Other problems](#other-problems)
- [Update or remove](#update-or-remove)

## Before you start

1. Set up the turntable with the Pro-Ject Control app and connect it to your network.
2. Play a record through the app once. If that does not work, Home Assistant cannot make
   it work either.
3. Give the turntable and your speakers a fixed IP address in your router. This is not
   required, but it prevents problems later.

You need Home Assistant 2026.10 or newer, on the same network as the turntable.

## Install

**With HACS:** add this repository as a custom repository of the type *Integration*, and
download it.

**By hand:** copy the folder `custom_components/pro_ject_turntable` to the
`custom_components` folder of your configuration.

Then:

1. Restart Home Assistant.
2. Go to **Settings > Devices & services**. The turntable is usually found by itself.
   Choose **Add** and confirm.
3. Not found? Choose **Add integration**, search for *Pro-Ject Streaming Turntable* and
   enter the IP address. The Pro-Ject Control app and your router both show it.

If the address changes later, open the menu of the integration and choose
**Reconfigure**.

## Choose who may change settings

Everyone in your household can turn the turntable on and off. For the other settings,
open the integration and choose **Configure**:

| Choice | Who may change settings |
| --- | --- |
| Everyone | every user |
| Administrators only (default) | administrators |
| Administrators and selected users | administrators and the users you pick |

Automations may always change settings. This is a safeguard for your household, not
security: anyone on your network can still use the app or the web page of the turntable.

## What every control does

| Control | What it does |
| --- | --- |
| **Power** | On, or network standby. This does not start or stop the platter. |
| **Start streaming when a record plays** | The turntable starts the chosen speaker by itself when it notices a record. |
| **Speaker for automatic streaming** \* | The speaker that is started. |
| **Auto standby** | How long the turntable waits before it goes to standby. |
| **Stream delay** | *Low* gives less delay, *High* gives a steadier stream on weak Wi-Fi. Start with *Medium*. |
| **Lossless audio** | Sends 24-bit/48 kHz audio to supported devices. It needs about six times more bandwidth. Leave it off if you are not sure. |
| **Second stream** | An extra MP3 stream, for example for a web browser. |
| **Volume, mute, balance, bass, treble, loudness, equalizer** \* | Sound settings of the turntable itself. They may do nothing on your model. |
| **Language of the turntable** \* | English or German. |

\* Off by default. To use it, open the device page, choose the hidden or disabled entity,
open its settings and turn on **Enabled**. It appears after about half a minute.

Changes made in the Pro-Ject Control app show up in Home Assistant right away.

## Play a record

1. Make sure the speaker has power and is connected to the network.
2. Turn on **Power**.
3. Choose the speaker under **Speaker for automatic streaming**, and turn on **Start
   streaming when a record plays**. The turntable remembers the speaker that was started
   last. If you start another one, that one becomes the choice for the next time.
4. Start the platter and lower the needle.

The turntable does not always start by itself. If it stays silent, start the stream in the
Pro-Ject Control app, or use the Stream Control button on the side of the turntable. The
automation below also helps.

**When you are done, stop the record first and then turn off the power.** While the
turntable still hears a record, it can wake itself from standby within seconds.

## Start the music when the turntable is switched on

The integration has no start button yet. With the steps below, Home Assistant connects the
speaker as soon as the turntable is switched on. This is for people who are comfortable
editing `configuration.yaml`.

**1. Find the ID of your speaker.** Open this address in a browser, with the IP address of
your turntable:

```text
http://TURNTABLE_IP/api/getRows?path=pst:mediaRendererList&roles=title,id&from=0&to=50
```

Copy the ID behind the name of the speaker. It starts with `uuid:`.

**2. Add a command** to `configuration.yaml`. If you already have `rest_command:`, add only
the lines below it.

```yaml
rest_command:
  turntable_start_stream:
    url: "http://TURNTABLE_IP/api/setData"
    method: post
    content_type: "application/json"
    payload: '{"path":"pst:stream","role":"activate","value":{"type":"string_","string_":"{{ speaker }}"}}'
    timeout: 15
```

Restart Home Assistant after you add `rest_command:` for the first time.

**3. Add an automation.** Replace the two entities and the speaker ID with your own.

```yaml
alias: Start the music when the turntable is switched on
mode: single
triggers:
  - trigger: state
    entity_id: switch.my_turntable_power
    from: "off"
    to: "on"
actions:
  - delay:
      seconds: 3
  - repeat:
      while:
        - condition: template
          value_template: >
            {{ repeat.index <= 30
               and is_state('switch.my_turntable_power', 'on')
               and states('media_player.my_speaker') not in ['playing', 'buffering'] }}
      sequence:
        - action: rest_command.turntable_start_stream
          data:
            speaker: "uuid:SPEAKER_ID"
          response_variable: answer
          continue_on_error: true
        - wait_template: "{{ is_state('media_player.my_speaker', 'playing') }}"
          timeout:
            seconds: "{{ 12 if answer is defined and answer.status == 200 else 3 }}"
```

The automation tries more than once for a reason. Right after it is switched on, the
turntable sometimes does not know the speaker yet. It then refuses the command with status
500 and the message *Device doesn't exist*. This can take more than a minute.

> **Keep the check that the speaker is not playing.** The same command *stops* the music
> when the speaker is already playing the turntable.

## Use more than one speaker

Send the command from the previous chapter once for every speaker, each with its own ID. The
speakers then play together. To move the music to another room, start the new speaker first
and then stop the old one.

Do not play the address of the stream on a second speaker with `media_player.play_media`.
That works at first, but the music stops there about half a minute after you stop the
speaker that the turntable started itself.

## When there is no sound

Check these in order:

1. **Is the needle in the music?** The run-in groove is almost silent.
2. **Does the speaker have power?** A speaker behind a light switch is easy to forget. After
   it gets power, wait about a minute.
3. **Is the right speaker chosen**, and is it not muted or very quiet?
4. **Start the stream by hand** in the Pro-Ject Control app or with the Stream Control
   button. If you hear music now, only the automatic start failed.
5. **Turn off Lossless audio** and set **Stream delay** to *Medium*.
6. **Does the music stop after a few seconds?** Then the Wi-Fi connection of the speaker is
   the first suspect. Unplug the speaker for 10 seconds, or connect it with a cable.
7. **Unplug the turntable** for 10 seconds and try again.

## Other problems

| Problem | What to do |
| --- | --- |
| The turntable is *unavailable* | Check that it has power and network. If its address changed, use **Reconfigure**. It comes back by itself. |
| "You are not allowed to change the settings" | Ask an administrator, or change the choice under **Configure**. |
| It turns on again right after you turn it off | Stop the record first. |
| A speaker is missing | Give it power and wait a few minutes. The turntable can lose a speaker for a minute or so after it is switched on; the Pro-Ject Control app does not show it then either. Home Assistant reads the list every 5 minutes. |
| A setting is missing | Your model does not have it, or the entity is off by default. |
| Changes in the app show up late | Home Assistant then falls back to reading every 30 seconds. Reload the integration. |

Still stuck? Open the menu of the integration, choose **Download diagnostics** and add the
file to an issue. It contains no addresses, room names or user names.

## Update or remove

**Update:** download the new version in HACS, or replace the folder, and restart Home
Assistant. Your settings stay.

**Remove:** delete the integration under **Settings > Devices & services** first. Then remove
it from HACS, or delete the folder, and restart. The turntable keeps its own settings.
