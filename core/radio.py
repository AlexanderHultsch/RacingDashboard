"""Radio: Spotify on the gaming PC by the car's ignition (docs/RADIO.md). Windows, standard library only.

Spotify is controlled with the Windows media keys (play / pause is one key, plus next and previous); whether it
plays and the song come from the title of the Spotify desktop window ("Artist - Song" while playing, "Spotify",
"Spotify Free" or "Spotify Premium" when paused). Media keys are global: no window is brought to the front, so the
game keeps the focus. The volume is Spotify's own in the Windows volume mixer (core/appvolume.py), not the PC's:
the game's sound stays as it is.

The automatic part behaves like a car's radio (owner, 12 December 2026): ignition on, and after START_DELAY_S the
music plays, fading in from silence to the set volume over FADE_IN_S (the head unit boots); while the starter cranks
the sound is cut (Spotify's volume 0, the song runs on) and comes back AFTER_CATCH_S after the engine has caught
(or the starter stopped), fading in over BACK_FADE_S; ignition off pauses and puts the volume back; a stall changes
nothing. Leaving the track for the game's menus (the frame's error not_driving, "NOT ON TRACK") or closing the game
after driving pauses too, so Spotify is paused when the next session starts (owner); the pause menu while driving
changes nothing. It reacts to changes only, while the RADIO switch is on and the game sends live data; the first live
frame after a gap sets the starting state without acting. Play / pause is pressed only when Spotify is not yet in the
wanted state. The switch is kept by the bridge in config/settings.json (key "radio").
"""
import sys
import time

import appvolume
import keys

POLL_S = 1.0                      # how often the Spotify window title is read
RUNNING_RPM = 200                 # games without engine_running: the engine runs above this
LEFT_TRACK = ("not_driving", "no_game")   # frame errors after driving: the menus (not on track), the game closed
CRANK_RPM = 30                    # ignition on, engine not running, the engine turning: the starter cranks
START_DELAY_S = 0.5               # ignition on -> the music starts (the head unit boots)
FADE_IN_S = 1.0                   # ... fading in from silence over this
AFTER_CATCH_S = 1.0               # the engine caught (or the starter stopped) -> the sound comes back after this
BACK_FADE_S = 0.5                 # ... fading in over this
FADE_STEP_S = 0.05                # volume steps during a fade (20 a second)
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


def car_state(frame: dict) -> tuple[bool, bool, bool]:
    """(ignition on, engine running, starter cranking) from a frame: the game's own flags where it sends them (ACE,
    demo), else the engine runs above RUNNING_RPM and the ignition is on while it runs (ACR, iRacing, DiRT Rally
    2.0: no cranking to see there). Cranking: ignition on, the engine not running but turning (above CRANK_RPM)."""
    rpm = frame.get("rpm") or 0
    flag = frame.get("engine_running")
    running = flag if isinstance(flag, bool) else rpm > RUNNING_RPM
    ignition = frame.get("ignition")
    if not isinstance(ignition, bool):
        ignition = running
    cranking = isinstance(flag, bool) and ignition and not running and rpm > CRANK_RPM
    return ignition, running, cranking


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
        self.car = None                                # (ignition, running, cranking) of the last live frame; None after a gap
        self.target = None                             # the set volume while it is faded or cut (put back afterwards)
        self.fade = None                               # (start, seconds, from, to) while the volume fades in
        self.last_step = -1e9
        self.play_at = None                            # ignition on: when the music starts
        self.dip, self.release_at = False, None        # the sound cut while the starter cranks; when it comes back
        self.session = False                           # on the track since the last menu (live frames seen)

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
        self._timers(now)
        live = bool(frame.get("connected")) and frame.get("status") == "live" and not frame.get("error")
        if self.on and self.session and frame.get("error") in LEFT_TRACK:
            self.session = False                       # back in the menus, or the game closed: pause for the next start
            self._leave()
        if self.on and live:
            self.session = True
        if not self.on or not live:
            self.car = None
            if self.dip and self.release_at is None:   # paused while cranking: the sound must not stay cut
                self.release_at = now + AFTER_CATCH_S
            return
        state = car_state(frame)
        before, self.car = self.car, state
        if before is None:                             # the first live frame: the starting state, no action
            return
        (ign0, run0, _), (ign1, run1, crank1) = before, state
        if ign0 and not ign1:
            self._ignition_off()
            return
        if not ign0 and ign1:
            self.play_at = now + START_DELAY_S
        # the starter cranks; or the engine caught without a crank to see, the ignition already on: cut the sound
        if ign1 and (crank1 or (run1 and not run0 and ign0)) and not self.dip:
            self._cut(now)
        if self.dip:
            if crank1:
                self.release_at = None
            elif self.release_at is None:              # caught, or the starter stopped: the sound comes back soon
                self.release_at = now + AFTER_CATCH_S

    # ---------------------------------------------------------------- the automatic part, step by step

    def _level(self, level: float) -> None:
        try:
            if self.set_volume(round(level, 3)) is not None:
                self.volume = round(level, 3)
        except OSError as error:
            self.log("radio", "volume error", repr(error))

    def _timers(self, now: float) -> None:
        if self.play_at is not None and now >= self.play_at:
            self.play_at = None
            self._start(now)
        if self.dip and self.release_at is not None and now >= self.release_at:
            self.dip, self.release_at = False, None
            if self.target is not None:
                self.fade = (now, BACK_FADE_S, 0.0, self.target)
            self.log("radio", "auto", "sound back: engine running")
        if self.fade is not None and now - self.last_step >= FADE_STEP_S:
            start, seconds, low, high = self.fade
            share = min(1.0, max(0.0, (now - start) / seconds))
            self._level(low + (high - low) * share)
            self.last_step = now
            if share >= 1.0:
                self.fade, self.target = None, None

    def _remember(self) -> None:
        if self.target is None and self.fade is None:
            self.target = self.volume

    def _start(self, now: float) -> None:
        """Ignition on, START_DELAY_S later: play, fading in (or silent while the starter cranks)."""
        self.poll(now)
        if self.app != "running" or self.playing:      # already playing (started by hand): leave it as it is
            return
        self._remember()
        if self.target is not None:
            self._level(0.0)
        self.send(VK["play_pause"])
        self.playing = True                            # until the next poll reads the title again
        self.last_poll = now
        self.log("radio", "auto", "play: ignition on")
        if not self.dip and self.target is not None:
            self.fade = (now, FADE_IN_S, 0.0, self.target)

    def _cut(self, now: float) -> None:
        self.dip, self.release_at = True, None
        if self.app != "running":
            return
        self._remember()
        self.fade = None
        if self.target is not None:
            self._level(0.0)
        self.log("radio", "auto", "sound off: starter")

    def _restore(self) -> None:
        self.play_at, self.fade, self.dip, self.release_at = None, None, False, None
        if self.target is not None:
            self._level(self.target)
            self.target = None

    def _leave(self) -> None:
        self.car = None
        self.poll()
        if self.app == "running" and self.playing:
            self.send(VK["play_pause"])
            self.playing = False
            self.log("radio", "auto", "pause: left the track")
        self._restore()

    def _ignition_off(self) -> None:
        self.poll()
        if self.app == "running" and self.playing:
            self.send(VK["play_pause"])
            self.playing = False
            self.log("radio", "auto", "pause: ignition off")
        self._restore()                                # the set volume again for next time

    def action(self, name: str) -> tuple[bool, str]:
        if name not in ACTIONS:
            return False, "unknown radio action"
        if name in ("on", "off"):
            self.on = name == "on"
            self.car = None
            self._restore()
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
            base = self.target if self.target is not None else self.volume
            self.play_at, self.fade, self.dip, self.release_at, self.target = None, None, False, None, None
            if base is None:
                return False, "Spotify has no sound yet: play a song first"
            try:
                level = self.set_volume(round(min(1.0, max(0.0, base + VOLUME_STEP[name])), 2))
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
