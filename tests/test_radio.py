"""Radio (docs/RADIO.md): the automatic rule, the Spotify window title, the switch and the buttons, without Windows.

Run: python -m unittest discover tests
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))

import radio  # noqa: E402

LIVE = {"connected": True, "status": "live", "error": None}


def frame(ignition=None, running=None, rpm=0, **extra):
    return {**LIVE, "ignition": ignition, "engine_running": running, "rpm": rpm, **extra}


class FakeSpotify:
    """Spotify as the window title shows it; the play / pause key flips it."""

    def __init__(self, playing=False, running=True, volume=0.5):
        self.playing, self.running, self.sent, self.volume = playing, running, [], volume

    def get_volume(self):
        return self.volume

    def set_volume(self, level):
        if self.volume is None:
            return None
        self.volume = min(1.0, max(0.0, level))
        return self.volume

    def title(self):
        if not self.running:
            return None
        return "Neon Lines - Night Drive" if self.playing else "Spotify Premium"

    def send(self, vk):
        self.sent.append(vk)
        if vk == radio.VK["play_pause"]:
            self.playing = not self.playing


def make(on=True, **spotify):
    fake = FakeSpotify(**spotify)
    return radio.Radio(on=on, title=fake.title, send=fake.send, available=True,
                       get_volume=fake.get_volume, set_volume=fake.set_volume), fake


class Title(unittest.TestCase):
    def test_title(self):
        self.assertEqual(radio.parse_title(None), ("not running", None, None, None))
        self.assertEqual(radio.parse_title("Spotify Premium"), ("running", False, None, None))
        self.assertEqual(radio.parse_title("Spotify"), ("running", False, None, None))
        self.assertEqual(radio.parse_title("Neon Lines - Night Drive - Remastered"),
                         ("running", True, "Neon Lines", "Night Drive - Remastered"))
        self.assertEqual(radio.parse_title("Advertisement"), ("running", True, None, "Advertisement"))


class Rule(unittest.TestCase):
    def test_changes(self):
        self.assertEqual(radio.rule((False, False), (True, False)), ("play", "ignition on"))
        self.assertEqual(radio.rule((True, True), (False, False)), ("pause", "ignition off"))
        self.assertEqual(radio.rule((True, True), (True, False)), ("pause", "engine stalled"))
        self.assertEqual(radio.rule((True, False), (True, True)), ("play", "engine running"))
        self.assertIsNone(radio.rule((True, True), (True, True)))

    def test_games_without_an_ignition(self):
        self.assertEqual(radio.car_state(frame(rpm=900)), (True, True))          # ACR, iRacing, DR2: by the rpm
        self.assertEqual(radio.car_state(frame(rpm=0)), (False, False))
        self.assertEqual(radio.car_state(frame(ignition=True, running=False, rpm=0)), (True, False))   # ACE


class Auto(unittest.TestCase):
    def test_ignition_plays_a_stall_pauses_a_restart_plays(self):
        r, spotify = make()
        r.feed(frame(ignition=False, running=False), 0.0)                       # the starting state: no action
        self.assertEqual(spotify.sent, [])
        r.feed(frame(ignition=True, running=False), 1.0)
        self.assertTrue(spotify.playing)                                       # ignition on: plays
        r.feed(frame(ignition=True, running=True, rpm=900), 2.0)
        self.assertEqual(len(spotify.sent), 1)                                 # already playing: no second press
        r.feed(frame(ignition=True, running=False), 3.0)
        self.assertFalse(spotify.playing)                                      # stalled: paused
        r.feed(frame(ignition=True, running=True, rpm=900), 4.0)
        self.assertTrue(spotify.playing)                                       # running again: plays
        r.feed(frame(ignition=False, running=False), 5.0)
        self.assertFalse(spotify.playing)                                      # ignition off: paused

    def test_a_song_paused_by_hand_stays_paused(self):
        r, spotify = make(playing=True)
        r.feed(frame(ignition=True, running=True, rpm=900), 0.0)
        spotify.playing = False                                                # paused on the phone
        for t in range(1, 5):
            r.feed(frame(ignition=True, running=True, rpm=900), float(t))
        self.assertFalse(spotify.playing)
        self.assertEqual(spotify.sent, [])

    def test_off_no_data_and_no_spotify_do_nothing(self):
        r, spotify = make(on=False)
        r.feed(frame(ignition=False), 0.0)
        r.feed(frame(ignition=True), 1.0)
        self.assertEqual(spotify.sent, [])                                     # switch off
        r, spotify = make()
        r.feed(frame(ignition=False), 0.0)
        r.feed({"connected": False, "status": "pause"}, 1.0)
        r.feed(frame(ignition=True), 2.0)                                      # first live frame after a gap
        self.assertEqual(spotify.sent, [])
        r, spotify = make(running=False)
        r.feed(frame(ignition=False), 0.0)
        r.feed(frame(ignition=True), 1.0)
        self.assertEqual(spotify.sent, [])                                     # Spotify not running


class Buttons(unittest.TestCase):
    def test_switch_and_buttons(self):
        r, spotify = make(on=False)
        self.assertEqual(r.action("next"), (False, "radio off"))
        self.assertEqual(r.action("on"), (True, ""))
        self.assertEqual(r.action("next"), (True, ""))
        self.assertEqual(spotify.sent, [radio.VK["next"]])
        self.assertEqual(r.action("eject"), (False, "unknown radio action"))
        spotify.running = False
        self.assertEqual(r.action("previous"), (False, "Spotify not running"))
        self.assertFalse(radio.Radio(on=True, available=False).action("next")[0])   # not on Windows

    def test_volume_is_spotifys_own_not_the_pcs(self):
        r, spotify = make(volume=0.5)
        self.assertEqual(r.action("volume_down"), (True, ""))
        self.assertEqual(r.action("volume_down"), (True, ""))
        self.assertAlmostEqual(spotify.volume, 0.3)
        self.assertEqual(r.action("volume_up"), (True, ""))
        self.assertAlmostEqual(spotify.volume, 0.4)
        self.assertEqual(spotify.sent, [])                                     # no media key: the game stays as loud
        for _ in range(8):
            r.action("volume_up")
        self.assertEqual(spotify.volume, 1.0)                                  # never above 100 %
        r, spotify = make(volume=None)                                         # Spotify has not played yet
        self.assertEqual(r.action("volume_up"), (False, "Spotify has no sound yet: play a song first"))

    def test_frame_fields(self):
        r, spotify = make(playing=True)
        r.poll(0.0)
        self.assertEqual(r.public(), {"radio_on": True, "radio_app": "running", "radio_playing": True,
                                      "radio_artist": "Neon Lines", "radio_song": "Night Drive", "radio_volume": 50})
        spotify.playing = False
        r.poll(1.0)
        self.assertEqual((r.public()["radio_playing"], r.public()["radio_song"]), (False, "Night Drive"))   # last song kept


if __name__ == "__main__":
    unittest.main()
