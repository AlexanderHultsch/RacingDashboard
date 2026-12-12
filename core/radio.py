"""Radio: Spotify on the gaming PC by the car's ignition (docs/RADIO.md). Windows, standard library only.

Spotify is controlled with the Windows media keys (play / pause is one key, plus next and previous); whether it
plays and the song come from the title of the Spotify desktop window ("Artist - Song" while playing, "Spotify",
"Spotify Free" or "Spotify Premium" when paused). Media keys are global: no window is brought to the front, so the
game keeps the focus. The volume is Spotify's own in the Windows volume mixer (core/appvolume.py), not the PC's:
the game's sound stays as it is.

The automatic rule reacts to changes in the car (ignition on: play; ignition off or a stall: pause; the engine
running again: play), only while the RADIO switch is on and the game sends live data; the first live frame after a
gap sets the starting state without acting. Play / pause is pressed only when Spotify is not yet in the wanted state.
The switch is kept by the bridge in config/settings.json (key "radio").
"""
import sys
import time

import appvolume
import keys

POLL_S = 1.0                      # how often the Spotify window title is read
RUNNING_RPM = 200                 # games without engine_running: the engine runs above this
PAUSED_TITLES = {"spotify", "spotify free", "spotify premium"}
PROCESS = "spotify.exe"

VK = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1}
VOLUME_STEP = {"volume_up": 0.1, "volume_down": -0.1}   # Spotify's own volume, 10 % a press
ACTIONS = ("on", "off", *VK, *VOLUME_STEP)


def parse_title(title: str | None) -> tuple[str, bool | None, str | None, str | None]:
    """The Spotify window title -> (app, playing, artist, song). app: "running" or "not running"."""
    if title is None:
        return "not running", None, None, None
    text = title.strip()
    if not text or text.lower() in PAUSED_TITLES:
        return "running", False, None, None
    artist, sep, song = text.partition(" - ")
    return ("running", True, artist.strip(), song.strip()) if sep else ("running", True, None, text)


def car_state(frame: dict) -> tuple[bool, bool]:
    """(ignition on, engine running) from a frame: the game's own flags where it sends them (ACE, demo), else the
    engine runs above RUNNING_RPM and the ignition is on while it runs (ACR, iRacing, DiRT Rally 2.0)."""
    running = frame.get("engine_running")
    if not isinstance(running, bool):
        running = (frame.get("rpm") or 0) > RUNNING_RPM
    ignition = frame.get("ignition")
    if not isinstance(ignition, bool):
        ignition = running
    return ignition, running


def rule(before: tuple[bool, bool], now: tuple[bool, bool]) -> tuple[str, str] | None:
    """A change in the car -> ("play" | "pause", why), or None. Only changes act, so a song paused by hand stays
    paused until the next change."""
    (ign0, run0), (ign1, run1) = before, now
    if ign0 and not ign1:
        return "pause", "ignition off"
    if not ign0 and ign1:
        return "play", "ignition on"
    if ign1 and run0 and not run1:
        return "pause", "engine stalled"
    if ign1 and not run0 and run1:
        return "play", "engine running"
    return None


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    keys.user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

    def spotify_title() -> str | None:
        """The title of Spotify's main window (any visibility: minimised to the tray counts), None if Spotify is
        not running. The main window is a Chromium window with a title; Spotify's helper windows have none."""
        found = []

        def check(hwnd, _):
            title = keys.window_title(hwnd)
            if title:
                buffer = ctypes.create_unicode_buffer(64)
                keys.user32.GetClassNameW(hwnd, buffer, 64)
                if buffer.value.startswith("Chrome_WidgetWin") and keys.process_name(hwnd).lower() == PROCESS:
                    found.append(title)
                    return False
            return True

        keys.user32.EnumWindows(keys.ENUM_PROC(check), 0)
        return found[0] if found else None

    def send_media(vk: int) -> None:
        """A media key down and up (virtual key, extended): goes to whichever player listens, not to a window."""
        for flags in (keys.KEYEVENTF_EXTENDEDKEY, keys.KEYEVENTF_EXTENDEDKEY | keys.KEYEVENTF_KEYUP):
            event = keys.INPUT(type=keys.INPUT_KEYBOARD)
            event.ki = keys.KEYBDINPUT(vk, 0, flags, 0, 0)
            keys.user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(keys.INPUT))

    AVAILABLE = True
else:
    def spotify_title() -> str | None:
        return None

    def send_media(vk: int) -> None:
        pass

    AVAILABLE = False


class Radio:
    """The switch, Spotify's state and the automatic rule. feed() is called with every frame of the reader;
    action() by the pages. title / send can be replaced (tests)."""

    def __init__(self, on: bool = False, title=spotify_title, send=send_media, available: bool = AVAILABLE,
                 log=lambda *a: None, get_volume=None, set_volume=None):
        self.on = bool(on)
        self.title, self.send, self.available, self.log = title, send, available, log
        self.get_volume = get_volume or (lambda: appvolume.get(PROCESS))
        self.set_volume = set_volume or (lambda level: appvolume.set_level(PROCESS, level))
        self.volume = None                             # Spotify's own volume 0..1, None = no sound session yet
        self.app, self.playing, self.artist, self.song = ("not running" if available else "unavailable"), None, None, None
        self.last_poll = -1e9
        self.car = None                                # (ignition, running) of the last live frame; None after a gap

    def poll(self, now: float | None = None) -> None:
        self.last_poll = time.monotonic() if now is None else now
        if not self.available:
            return
        try:
            app, playing, artist, song = parse_title(self.title())
        except OSError as error:                       # a window closing while it is read
            self.log("radio", "error", repr(error))
            return
        self.app, self.playing = app, playing
        try:
            self.volume = self.get_volume() if app == "running" else None
        except OSError as error:
            self.log("radio", "volume error", repr(error))
            self.volume = None
        if playing:                                    # paused: keep showing the last song
            self.artist, self.song = artist, song
        elif app != "running":
            self.artist, self.song = None, None

    def feed(self, frame: dict, now: float) -> None:
        if now - self.last_poll >= POLL_S:
            self.poll(now)
        live = bool(frame.get("connected")) and frame.get("status") == "live" and not frame.get("error")
        if not self.on or not live:
            self.car = None
            return
        state = car_state(frame)
        before, self.car = self.car, state
        if before is None:                             # the first live frame: the starting state, no action
            return
        change = rule(before, state)
        if change is not None:
            self.auto(*change)

    def auto(self, want: str, why: str) -> None:
        self.poll()
        if self.app != "running":
            return
        if (want == "play") != bool(self.playing):
            self.send(VK["play_pause"])
            self.log("radio", "auto", f"{want}: {why}")
            self.playing = want == "play"              # until the next poll reads the title again
            self.last_poll = -1e9

    def action(self, name: str) -> tuple[bool, str]:
        if name not in ACTIONS:
            return False, "unknown radio action"
        if name in ("on", "off"):
            self.on = name == "on"
            self.car = None
            self.log("radio", "switch", name)
            return True, ""
        if not self.on:
            return False, "radio off"
        if not self.available:
            return False, "the radio works on Windows only"
        self.poll()
        if self.app != "running":
            return False, "Spotify not running"
        if name in VOLUME_STEP:                        # Spotify's own volume: the game's sound stays as it is
            if self.volume is None:
                return False, "Spotify has no sound yet: play a song first"
            try:
                level = self.set_volume(round(self.volume + VOLUME_STEP[name], 2))
            except OSError as error:
                return False, f"volume: {error}"
            if level is None:
                return False, "Spotify has no sound yet: play a song first"
            self.volume = level
            self.log("radio", "button", f"{name} {round(level * 100)} %")
            return True, ""
        self.send(VK[name])
        self.log("radio", "button", name)
        self.last_poll = time.monotonic() - POLL_S + 0.3   # read the new state soon
        return True, ""

    def public(self) -> dict:
        """The frame fields for the pages."""
        return {"radio_on": self.on, "radio_app": self.app, "radio_playing": self.playing,
                "radio_artist": self.artist, "radio_song": self.song,
                "radio_volume": None if self.volume is None else round(self.volume * 100)}
