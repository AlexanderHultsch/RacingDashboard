"""Assetto Corsa Rally connector: the ACC layout and the translation, without the game.

Run: python -m unittest discover tests
"""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))

import telemetry  # noqa: E402
from kunos import Physics  # noqa: E402

spec = importlib.util.spec_from_file_location("acr_connector", ROOT / "games" / "acr" / "connector.py")
acr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(acr)


def put(field, value: str):
    for i, ch in enumerate(value):
        field[i] = ord(ch)


def build():
    ph, gr, st = Physics(), acr.Graphics(), acr.Static()
    ph.packetId, ph.gear, ph.rpms, ph.speedKmh, ph.gas, ph.clutch = 9, 4, 6200, 112.3, 0.8, 1.0
    ph.steerAngle, ph.brakeBias, ph.airTemp, ph.roadTemp, ph.fuel, ph.tc = -0.5, 0.58, 291.15, 300.15, 40.0, 1.0
    ph.currentMaxRpm = 7800
    put(gr.currentTime, "01:02.345")
    gr.distanceTraveled, gr.TC, gr.ABS = 2500.0, 3, 0
    gr.carCoordinates[0][0], gr.carCoordinates[0][2] = 120.5, -340.25
    put(st.carModel, "Lancia Delta HF Integrale")
    put(st.track, "Afon Bidno")
    st.trackSplineLength = 10000.0
    return ph, gr, st


class Layout(unittest.TestCase):
    def test_acc_offsets(self):
        # ACC SPageFileGraphic / SPageFileStatic offsets (sequential reading, UTF-16 strings, 4-byte alignment)
        self.assertEqual(acr.Graphics.completedLaps.offset, 132)
        self.assertEqual(acr.Graphics.distanceTraveled.offset, 156)
        self.assertEqual(acr.Graphics.carCoordinates.offset, 256)
        self.assertEqual(acr.Static.track.offset, 134)
        self.assertEqual(acr.Static.maxRpm.offset, 412)
        self.assertEqual(acr.Static.trackSplineLength.offset, 520)


class Parse(unittest.TestCase):
    def test_values(self):
        ph, gr, st = build()
        v = acr.parse(bytes(ph), bytes(gr), bytes(st))
        self.assertEqual((v["gear"], v["rpm"], v["rpm_max"]), (3, 6200, 7800))     # ACC 4 = 3rd; max from physics
        self.assertEqual(v["speed_kmh"], 112.3)
        self.assertEqual((v["car"], v["track"]), ("Lancia Delta HF Integrale", "Afon Bidno"))
        self.assertEqual(v["lap_ms"], 62345)
        self.assertEqual((v["lap_pos"], v["track_length_m"]), (0.25, 10000.0))
        self.assertEqual((v["pos_x"], v["pos_y"]), (120.5, -340.25))
        self.assertEqual((v["tc_level"], v["abs_level"], v["brake_bias"]), (3, 0, 0.58))
        self.assertTrue(v["tc_active"])
        self.assertEqual((v["air_c"], v["road_c"]), (18.0, 27.0))        # Kelvin -> Celsius
        self.assertEqual(v["steer"], -0.5)
        self.assertEqual(v["status"], "live")
        self.assertTrue(set(v) <= set(telemetry.FIELDS), set(v) - set(telemetry.FIELDS))
        self.assertIsNone(telemetry.check(dict(telemetry.blank(), **v, connected=True)))

    def test_paused_and_clock(self):
        ph, gr, st = build()
        ph.rpms = ph.gear = 0
        ph.speedKmh = ph.gas = ph.brake = 0.0
        self.assertEqual(acr.parse(bytes(ph), bytes(gr), bytes(st))["status"], "pause")
        for raw, ms in (("00:11.596", 11596), ("1:02:03.004", 3723004), ("00:00.000", None), ("", None), ("--:--", None)):
            field = acr.Graphics().currentTime
            put(field, raw)
            self.assertEqual(acr.clock_ms(field), ms, raw)

    def test_boost(self):
        ph, gr, st = build()
        self.assertEqual(acr.parse(bytes(ph), bytes(gr), bytes(st))["boost_bar"], 0.0)  # Lancia: no turbo, just 0
        ph.turboBoost, st.maxTurboBoost = 0.9, 1.4
        values = acr.parse(bytes(ph), bytes(gr), bytes(st))
        self.assertEqual((values["boost_bar"], values["boost_max_bar"]), (0.9, 1.4))

    def test_wheel_slip(self):
        ph, gr, st = build()
        self.assertIsNone(acr.parse(bytes(ph), bytes(gr), bytes(st))["wheel_slip"])
        ph.slipRatio[2], ph.slipRatio[3] = 0.4, 9.0                         # far too fast: capped at 3
        values = acr.parse(bytes(ph), bytes(gr), bytes(st))
        self.assertEqual(values["wheel_slip"], [0.0, 0.0, 0.4, 3.0])
        self.assertNotIn("wheel_lock", values)                              # ACR has no lock flag

    def test_static_rpm_wins(self):
        ph, gr, st = build()
        st.maxRpm = 8000
        self.assertEqual(acr.parse(bytes(ph), bytes(gr), bytes(st))["rpm_max"], 8000)


class StageFinish(unittest.TestCase):
    """The finish (clock stops, the car rolls on), the learned stage length and the stale first frames."""

    def run_frames(self, stage, frames):
        out = []
        for t, track, length, clock, dist in frames:
            values = {"track": track, "track_length_m": length, "lap_ms": clock}
            out.append(dict(stage.update(values, dist, t)))
        return out

    def stage_run(self, clock_end=300000, finish=5400.0, game_length=5400.0, t0=0.0):
        """Frames of one stage: 3 stale frames at the start, driving at 30 m/s, the finish, 40 m roll-out."""
        frames = [(t0 + i * 0.1, "Loutraki", game_length, None, 0.0) for i in range(3)]
        t, dist, clock = t0 + 0.3, 0.0, 0
        while dist < finish:
            t, dist, clock = t + 0.1, min(finish, dist + 3.0), clock + 100
            frames.append((t, "Loutraki", game_length, clock, dist))
        stopped = clock
        for _ in range(14):                                  # the clock stands, the car rolls on 42 m
            t, dist = t + 0.1, dist + 3.0
            frames.append((t, "Loutraki", game_length, stopped, dist))
        return frames, stopped

    def test_finish_when_the_clock_stops_and_the_car_rolls_on(self):
        stage = acr.Stage()
        frames, stopped = self.stage_run()
        out = self.run_frames(stage, frames)
        self.assertEqual([o["lap_pos"] for o in out[:3]], [None, None, None])     # stale first frames
        self.assertLess(out[50]["lap_pos"], 0.5)
        self.assertIsNone(out[-15]["last_ms"])                                # before the finish
        self.assertEqual((out[-1]["lap_pos"], out[-1]["last_ms"]), (1.0, stopped))
        self.assertEqual(out[-1]["session_id"], "acr-5400")
        self.assertEqual(stage.lengths, {"Loutraki": 5400.0})                 # learned from the finish

    def test_a_pause_is_not_a_finish(self):
        stage = acr.Stage()
        frames = [(i * 0.1, "Loutraki", 5400.0, 1000 + i * 100, 300.0 + i * 3) for i in range(10)]
        frames += [(1.0 + i * 0.1, "Loutraki", 5400.0, 1900, 327.0) for i in range(30)]   # clock and car stand
        out = self.run_frames(stage, frames)
        self.assertNotEqual(out[-1]["lap_pos"], 1.0)
        self.assertIsNone(out[-1]["last_ms"])

    def test_a_wrong_stage_length_is_learned_for_the_next_start(self):
        stage = acr.Stage()
        frames, _ = self.stage_run(game_length=10773.6)                       # ACR says another stage's length
        out = self.run_frames(stage, frames)
        self.assertEqual(out[-1]["track_length_m"], 10773.6)                  # this run keeps the length it had
        self.assertEqual(stage.lengths, {"Loutraki": 5400.0})
        again, _ = self.stage_run(game_length=10773.6, t0=100.0)              # the restart: clock empty, distance 0
        out = self.run_frames(stage, again)
        self.assertEqual((out[5]["track_length_m"], out[5]["session_id"]), (5400.0, "acr-5400"))
        self.assertAlmostEqual(out[-15]["lap_pos"], 1.0, places=3)            # 1.0 at the finish line now

    def test_learned_lengths_are_kept_in_a_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "acr_stages.json"
            stage = acr.Stage(path)
            self.run_frames(stage, self.stage_run(game_length=10773.6)[0])
            self.assertEqual(acr.Stage(path).lengths, {"Loutraki": 5400.0})


if __name__ == "__main__":
    unittest.main()
