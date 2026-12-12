# Radio – Spotify by the car's ignition

The owner's idea (12 December 2026, short interview): Spotify on the gaming PC plays when the ignition goes on in the car and pauses when the ignition goes off or the engine stalls; songs can be skipped from the phone and the tablet. **Built** (12 December 2026) after a PNG mockup: `core/radio.py`, `ui/radio.html`, `ui/js/radio.js`, `ui/styles/radio/frame.css`, the `radio` card type (`ui/js/dashbox.js`, `ui/styles/dash/cards.css`), `tests/test_radio.py`. **Not yet tried in the game**: see "Open" below.

## What the owner chose

| Question | Answer |
| --- | --- |
| Where | **both**: a RADIO page for the phone (in the page arrows) and a RADIO card on the DASH (iPad) |
| How | **media keys, locally**: Windows media keys for play / pause, next, previous and volume; whether Spotify plays and the song come from the Spotify desktop window. No Spotify account set-up, works with Free and Premium, no album art |
| Automatic | **play at ignition on, pause at ignition off or a stall** (play again when the engine starts again) |
| Switch | **a RADIO ON / OFF button**, kept on the PC (all devices, survives a restart of the bridge, the launcher and the game). **Off: nothing happens at all** (no automatic play / pause, no buttons) |
| Buttons | **play / pause, next, previous, volume − / +**; the song and artist are shown as Spotify shows them (not asked, but free with the window title) |

## How it works

### The bridge (`core/radio.py`, Windows only, standard library)

- **Keys**: `SendInput` with the virtual media keys `VK_MEDIA_PLAY_PAUSE`, `VK_MEDIA_NEXT_TRACK`, `VK_MEDIA_PREV_TRACK`. Media keys are global: unlike the game keys (`core/keys.py`) **no window is brought to the front**, so the game keeps the focus.
- **Spotify's state**, read once a second: the top-level windows of the process `Spotify.exe` (`EnumWindows`, `GetWindowTextW`). While a song plays the title is "Artist - Song"; when paused it is "Spotify", "Spotify Free" or "Spotify Premium". No window: Spotify is not running.
- **Play and pause are one key**, so the bridge only presses it when the state is not yet the wanted one (play: only when paused; pause: only when playing) and reads the title again afterwards.
- **Volume** is **Spotify's own** in the Windows volume mixer (`core/appvolume.py`, Windows Core Audio through ctypes: the audio sessions of `Spotify.exe` on the default playback device), 10 % a press, 0–100 %; the game's sound stays as it is (owner, 12 December 2026: the media volume keys of the first version turned the whole PC down, the car too). The page shows the level ("PLAYING · VOL 60 %"). Before Spotify has played anything since it started it has no audio session: the button says "Spotify has no sound yet: play a song first".
- **Spotify not running**: the page and card say SPOTIFY NOT RUNNING, the buttons are off, nothing automatic happens (media keys could start or control another player).

### The automatic part: like a car's radio (owner, 12 December 2026)

Only while RADIO is ON and the game sends live data, and only on **changes**, so a song paused by hand stays paused until the next change:

| In the car | Radio |
| --- | --- |
| ignition off → on | after **0.5 s** Spotify plays (if paused), fading in from silence to the set volume over **1 s** (the head unit boots) |
| the starter cranks (ignition on, engine not running, the engine turning above 30 rpm) | the sound is **cut at once**: Spotify's own volume to 0, the song runs on |
| the engine caught (or the starter stopped without a catch) | the sound comes back **1 s later**, fading in over **0.5 s** |
| a stall (ignition still on) | **nothing**: the music plays on, as in a car |
| ignition on → off | pause (if playing); the set volume is put back for next time |
| back to the game's menus (track or car selection: the frame says NOT ON TRACK) or the game closed, after driving | pause (if playing), once; so Spotify is paused when the next session starts (owner, 12 December 2026). The pause menu while driving changes nothing; music started by hand in the menus is left alone |

- The fades and the cut use Spotify's own volume (`core/appvolume.py`), never pause, so the song does not stop for the start. The constants are at the top of `core/radio.py`.
- Cranking can only be seen where the game sends the engine state (ACE, demo). Where it does not, but sends the ignition, the sound is cut when the engine catches; in games without either (ACR, iRacing, DiRT Rally 2.0) the ignition counts as on while the engine runs, so the music simply starts 0.5 s after the engine.
- A pause of the game while the starter cranks does not leave the sound cut. VOL − / + during a fade or a cut ends it and sets the volume from the set level.

- **Ignition and engine per game**: `ignition` and `engine_running` where the game sends them (ACE, demo); otherwise the engine counts as running above 200 rpm and the ignition as on while it runs (Assetto Corsa Rally, iRacing, DiRT Rally 2.0).
- **No live data** (game closed, menus, pause, no connection): no action; the music stays as it is. The first live frame after that sets the starting state without acting (no play just because the dashboard reconnected).
- Every automatic action is written to the log (`radio | auto | play: ignition on`).

### The switch

- `RADIO` ON / OFF in `config/settings.json` (key `radio`), like the game choice: the same on every device, kept over restarts. Default **OFF** (nothing changes for someone who does not use it).
- OFF: no automatic action, the buttons are hidden or greyed, no media key is ever sent. ON: everything above.

### Frame and API

- Frame fields (`core/telemetry.py`, filled by the bridge, not by a connector): `radio_on` (the switch), `radio_app` (`running`, `not running`, `unavailable` off Windows), `radio_playing` (true / false / null), `radio_song` (the window title while playing, else the last song or null).
- `POST /api/radio` with `{"action": "on" | "off" | "play_pause" | "next" | "previous" | "volume_up" | "volume_down"}`; refused (`radio off`) while the switch is off, except `on`.

### The pages (look: PNG mockups first)

- **RADIO page** (phone, `/radio`): the frame and segment title of the other phone pages, in the page arrows after STARTUP. ON / OFF switch, the song, previous / play-pause / next, volume − / +. The play-pause button shows the state (playing / paused).
- **RADIO card** (DASH, iPad): the same in a card, on the dash maps of every game. On Assetto Corsa EVO and the demo it takes the place of **PIT LIMITER** (owner, 12 December 2026): those maps were full with 15 cards, and a 16th card (six columns, or four rows) made every card too small.
- OFF: only the switch (and "RADIO OFF").

## Open

- In the game: does Spotify react to the media keys while ACE has the focus (it should: they are system keys)? Does the window title change as expected with the owner's Spotify version (it can differ between versions and languages)?
- Tested without the game: the automatic rule, the window title, the switch and buttons with a fake Spotify (`tests/test_radio.py`), `/api/radio` (`tests/test_server.py`). Seen on the owner's PC: the Spotify window is found (title "Spotify Premium" while paused).
