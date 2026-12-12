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


def drive(r, t0, t1, state, step=0.05):
    """Feed the same car state from t0 to t1 (seconds), like the reader does."""
    t = t0
    while t <= t1 + 1e-9:
        r.feed(state, round(t, 3))
        t += step
    return t1


OFF = frame(ignition=False, running=False, rpm=0)
ON = frame(ignition=True, running=False, rpm=0)
CRANK = frame(ignition=True, running=False, rpm=180)
RUN = frame(ignition=True, running=True, rpm=900)


class CarState(unittest.TestCase):
    def test_flags_and_cranking(self):
        self.assertEqual(radio.car_state(CRANK), (True, False, True))
        self.assertEqual(radio.car_state(RUN), (True, True, False))
        self.assertEqual(radio.car_state(frame(rpm=900)), (True, True, False))     # ACR, iRacing, DR2: by the rpm
        self.assertEqual(radio.car_state(frame(rpm=0)), (False, False, False))
        self.assertEqual(radio.car_state(frame(rpm=150)), (False, False, False))   # no cranking to see there


class LikeACar(unittest.TestCase):
    def test_ignition_on_plays_after_half_a_second_fading_in(self):
        r, spotify = make(volume=0.5)
        drive(r, 0.0, 1.0, OFF)
        drive(r, 1.05, 1.5, ON)
        self.assertFalse(spotify.playing)                                      # not yet: the head unit boots
        drive(r, 1.55, 1.7, ON)
        self.assertTrue(spotify.playing)
        self.assertLess(spotify.volume, 0.2)                                   # starts quiet ...
        drive(r, 1.75, 3.0, ON)
        self.assertAlmostEqual(spotify.volume, 0.5)                            # ... and fades in to the set volume

    def test_the_starter_cuts_the_sound_and_it_comes_back_after_the_catch(self):
        r, spotify = make(volume=0.6)
        drive(r, 0.0, 0.5, OFF)
        drive(r, 0.55, 3.0, ON)                                                # playing at 0.6
        drive(r, 3.05, 4.0, CRANK)
        self.assertEqual((spotify.volume, spotify.playing), (0.0, True))       # cut, the song runs on
        drive(r, 4.05, 4.9, RUN)
        self.assertEqual(spotify.volume, 0.0)                                  # still cut for a second
        drive(r, 4.95, 6.0, RUN)
        self.assertAlmostEqual(spotify.volume, 0.6)                            # back, faded in
        self.assertEqual(spotify.sent.count(radio.VK["play_pause"]), 1)       # never paused for the start

    def test_cranking_right_after_ignition_starts_silent(self):
        r, spotify = make(volume=0.4)
        drive(r, 0.0, 0.5, OFF)
        drive(r, 0.55, 0.7, ON)
        drive(r, 0.75, 1.5, CRANK)                                             # the start comes while cranking
        self.assertEqual((spotify.playing, spotify.volume), (True, 0.0))
        drive(r, 1.55, 3.5, RUN)
        self.assertAlmostEqual(spotify.volume, 0.4)

    def test_a_failed_start_brings_the_sound_back(self):
        r, spotify = make(volume=0.5)
        drive(r, 0.0, 0.5, OFF)
        drive(r, 0.55, 2.5, ON)
        drive(r, 2.55, 3.0, CRANK)
        drive(r, 3.05, 5.0, ON)                                                # the starter stopped, no catch
        self.assertAlmostEqual(spotify.volume, 0.5)

    def test_a_stall_keeps_playing_and_ignition_off_pauses(self):
        r, spotify = make(volume=0.5)
        drive(r, 0.0, 0.5, OFF)
        drive(r, 0.55, 2.5, ON)
        drive(r, 2.55, 3.5, RUN)                                               # caught without a crank seen: a short cut
        drive(r, 3.55, 6.0, RUN)
        drive(r, 6.05, 8.0, ON)                                                # stalled, ignition still on
        self.assertEqual((spotify.playing, spotify.volume), (True, 0.5))
        drive(r, 8.05, 8.5, OFF)
        self.assertFalse(spotify.playing)
        drive(r, 8.55, 8.6, CRANK)                                             # ignition on again (cranking at once)
        drive(r, 8.65, 8.7, OFF)                                               # and off before the radio started
        self.assertEqual((spotify.playing, spotify.volume), (False, 0.5))      # the set volume is back for next time

    def test_a_pause_while_cranking_does_not_leave_the_sound_cut(self):
        r, spotify = make(volume=0.5)
        drive(r, 0.0, 0.5, OFF)
        drive(r, 0.55, 2.5, ON)
        drive(r, 2.55, 3.0, CRANK)
        drive(r, 3.05, 5.0, {"connected": True, "status": "pause"})            # the pause menu mid-crank
        self.assertAlmostEqual(spotify.volume, 0.5)

    def test_back_to_the_menus_pauses_the_pause_menu_does_not(self):
        r, spotify = make(volume=0.5)
        drive(r, 0.0, 0.5, OFF)
        drive(r, 0.55, 3.0, RUN)                                               # driving, music on
        spotify.playing = True
        drive(r, 3.05, 5.0, {"connected": True, "status": "pause"})            # the pause menu while driving
        drive(r, 5.05, 6.0, {"connected": False, "status": "pause", "error": "no_data"})   # frozen: no new data
        self.assertTrue(spotify.playing)
        drive(r, 6.05, 7.0, RUN)
        before = len(spotify.sent)
        drive(r, 7.05, 8.0, {"connected": True, "status": "off", "error": "not_driving"})   # back to the menus
        self.assertFalse(spotify.playing)
        self.assertEqual(len(spotify.sent) - before, 1)                        # paused once, not again and again
        spotify.playing = True                                                 # music started by hand in the menus
        drive(r, 8.05, 9.0, {"connected": True, "status": "off", "error": "not_driving"})
        self.assertTrue(spotify.playing)                                       # left alone: no new session yet
        drive(r, 9.05, 10.0, RUN)
        drive(r, 10.05, 10.5, {"error": "no_game"})                            # the game closed after driving
        self.assertFalse(spotify.playing)

    def test_a_song_paused_by_hand_stays_paused(self):
        r, spotify = make(playing=True)
        drive(r, 0.0, 0.5, RUN)
        spotify.playing = False                                                # paused on the phone
        drive(r, 0.55, 5.0, RUN)
        self.assertFalse(spotify.playing)
        self.assertEqual(spotify.sent, [])

    def test_off_no_data_and_no_spotify_do_nothing(self):
        r, spotify = make(on=False)
        drive(r, 0.0, 0.5, OFF)
        drive(r, 0.55, 2.0, ON)
        self.assertEqual(spotify.sent, [])                                     # switch off
        r, spotify = make()
        drive(r, 0.0, 0.5, OFF)
        r.feed({"connected": False, "status": "pause"}, 0.6)
        drive(r, 0.65, 2.0, ON)                                                # first live frame after a gap
        self.assertEqual(spotify.sent, [])
        r, spotify = make(running=False)
        drive(r, 0.0, 0.5, OFF)
        drive(r, 0.55, 2.0, ON)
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
