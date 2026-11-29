"""Assetto Corsa Rally connector: reads the game's shared memory (Windows).

Assetto Corsa Rally (Early Access, Unreal Engine 5) publishes the classic Kunos blocks with the ACC layout,
not the Assetto Corsa EVO one:
    Local\\acpmf_physics    800 bytes, the ACC physics page (core/kunos.py)
    Local\\acpmf_graphics   the ACC graphics page; ACR fills only a few fields (the stage clock as text,
                            the distance along the stage, the car's world position)
    Local\\acpmf_static     the ACC static page: car, stage (in the game's language), stage length
AC1 and ACC publish the same block names, so the connector reads them only while acr.exe runs.

Kunos publishes no ACR documentation: the field notes come from tools that read ACR (SimHub, MarvinsAIRA,
acr-overlay, ZTMZ Pacenote, live-telemetry-evo, nobonobo/ac-telemetry, jixy2012/acr-telemetry). ACR leaves
status, laps, damage, lights and wipers empty; temperatures are in Kelvin. In the pause menu the physics page is
blanked (or frozen): the connector reports a pause.

ACR has no finish signal and its stage length is sometimes wrong (another stage's length), so Stage follows each
stage: the finish is where the stage clock stops while the car rolls on (the distance keeps growing); the stage
length is learned from that distance and kept per stage (data/acr_stages.json); the first frames of a new stage,
which may still carry the last stage's distance, give no position.
Field notes and what is not verified yet: docs/ACR/NOTES.md.
"""
import json
import re
import time
from pathlib import Path
from ctypes import Structure, c_float, c_int32, c_uint16, sizeof

import log
import telemetry
import winmem
from kunos import Physics, boost, motion, slips

PHYSICS_TAG = "Local\\acpmf_physics"
GRAPHICS_TAG = "Local\\acpmf_graphics"
STATIC_TAG = "Local\\acpmf_static"
PROCESSES = ("acr.exe", "acr-Win64-Shipping.exe")
REOPEN_S = 2.0          # retry interval while the game is not running (a process check each time)
STALE_REOPEN_S = 5.0
SHIFT_PCT = 0.94        # ACR sends no shift signal: shift light from this rpm share
LIMITER_PCT = 0.99
KELVIN = 273.15
FINISH_STILL_S = 0.3    # the stage clock has not moved for this long ...
FINISH_ROLL_M = 20.0    # ... while the car rolled on this far: past the finish (a pause stops both)
STALE_FRAMES = 3        # frames without a position after a new stage starts (they may hold the last stage's distance)
NEW_STAGE_BACK_M = 200.0


def wchars(n):
    """A UTF-16 text field of n characters (2 bytes each on every system, unlike ctypes' c_wchar)."""
    return c_uint16 * n


class Graphics(Structure):            # ACC SPageFileGraphic, as far as the dashboard reads it
    _pack_ = 4
    _fields_ = [
        ("packetId", c_int32), ("status", c_int32), ("session", c_int32),
        ("currentTime", wchars(15)), ("lastTime", wchars(15)), ("bestTime", wchars(15)), ("split", wchars(15)),
        ("completedLaps", c_int32), ("position", c_int32), ("iCurrentTime", c_int32), ("iLastTime", c_int32),
        ("iBestTime", c_int32), ("sessionTimeLeft", c_float), ("distanceTraveled", c_float), ("isInPit", c_int32),
        ("currentSectorIndex", c_int32), ("lastSectorTime", c_int32), ("numberOfLaps", c_int32),
        ("tyreCompound", wchars(33)), ("replayTimeMultiplier", c_float), ("normalizedCarPosition", c_float),
        ("activeCars", c_int32), ("carCoordinates", (c_float * 3) * 60), ("carID", c_int32 * 60),
        ("playerCarID", c_int32), ("penaltyTime", c_float), ("flag", c_int32), ("penalty", c_int32),
        ("idealLineOn", c_int32), ("isInPitLane", c_int32), ("surfaceGrip", c_float), ("mandatoryPitDone", c_int32),
        ("windSpeed", c_float), ("windDirection", c_float), ("isSetupMenuVisible", c_int32),
        ("mainDisplayIndex", c_int32), ("secondaryDisplayIndex", c_int32), ("TC", c_int32), ("TCCut", c_int32),
        ("EngineMap", c_int32), ("ABS", c_int32), ("fuelXLap", c_float), ("rainLights", c_int32),
        ("flashingLights", c_int32), ("lightsStage", c_int32), ("exhaustTemperature", c_float), ("wiperLV", c_int32),
    ]


class Static(Structure):              # ACC SPageFileStatic, as far as the dashboard reads it
    _pack_ = 4
    _fields_ = [
        ("smVersion", wchars(15)), ("acVersion", wchars(15)), ("numberOfSessions", c_int32), ("numCars", c_int32),
        ("carModel", wchars(33)), ("track", wchars(33)), ("playerName", wchars(33)), ("playerSurname", wchars(33)),
        ("playerNick", wchars(33)), ("sectorCount", c_int32), ("maxTorque", c_float), ("maxPower", c_float),
        ("maxRpm", c_int32), ("maxFuel", c_float), ("suspensionMaxTravel", c_float * 4), ("tyreRadius", c_float * 4),
        ("maxTurboBoost", c_float), ("deprecated_1", c_float), ("deprecated_2", c_float),
        ("penaltiesEnabled", c_int32), ("aidFuelRate", c_float), ("aidTireRate", c_float),
        ("aidMechanicalDamage", c_float), ("aidAllowTyreBlankets", c_float), ("aidStability", c_float),
        ("aidAutoClutch", c_int32), ("aidAutoBlip", c_int32), ("hasDRS", c_int32), ("hasERS", c_int32),
        ("hasKERS", c_int32), ("kersMaxJ", c_float), ("engineBrakeSettingsCount", c_int32),
        ("ersPowerControllerCount", c_int32), ("trackSplineLength", c_float), ("trackConfiguration", wchars(33)),
    ]


def text(field) -> str:
    """A UTF-16 text field, up to its first NUL."""
    out = []
    for code in field:
        if code == 0:
            break
        out.append(code)
    return bytes(b for code in out for b in code.to_bytes(2, "little")).decode("utf-16-le", "replace").strip()


def clock_ms(field):
    """ACR writes the stage clock only as text ("00:11.596", "1:02:03.004"); None when empty or 0."""
    match = re.fullmatch(r"(?:(\d+):)?(\d+):(\d+)[.,](\d+)", text(field))
    if not match:
        return None
    h, m, s, frac = match.groups()
    ms = ((int(h or 0) * 60 + int(m)) * 60 + int(s)) * 1000 + int(frac.ljust(3, "0")[:3])
    return ms or None


def celsius(kelvin: float):
    return round(kelvin - KELVIN, 1) if kelvin > 150 else None


def blank(ph) -> bool:
    """The pause menu (and the stop zone) blanks the physics page while its packet counter runs on."""
    return ph.rpms == 0 and ph.gear == 0 and ph.speedKmh == 0 and ph.gas == 0 and ph.brake == 0


class Stage:
    """Follows one stage after the other: where it ends, how long it really is, and the stale first frames.

    update(values, distance, now) rewrites lap_pos, lap_progress, track_length_m, last_ms and session_id of a
    parsed frame. The finish: the clock (lap_ms) stands for FINISH_STILL_S while the distance grows by
    FINISH_ROLL_M from where it last ticked (ACR has no finish flag; at the flying finish the clock stops and the
    car rolls on, in a pause both stop). From the finish until the next stage starts the position is 1.0 (the
    analysis page ends the stage) and last_ms is the stage time. The finish distance becomes the stage's length
    (so the position is exactly 1.0 at the finish line from then on), used from the next start of that stage; the
    session_id holds the length, so the analysis starts a new run with the right sections. A new stage: another
    stage name, the clock back to nothing or to an earlier time, or the distance back by NEW_STAGE_BACK_M."""

    def __init__(self, path: Path | None = None):
        self.path = path
        self.lengths = {}
        if path is not None:
            try:
                self.lengths = {str(k): float(v) for k, v in json.loads(path.read_text(encoding="utf-8")).items()}
            except (OSError, ValueError, AttributeError):
                self.lengths = {}
        self.track = None
        self.length = None
        self._new_stage(None)

    def _new_stage(self, track) -> None:
        self.track = track
        self.length = None                              # chosen at the first frame with a stage length
        self.finished, self.finish_ms = False, None
        self.clock, self.tick_dist, self.tick_time = None, None, None
        self.distance = None
        self.skip = STALE_FRAMES

    def _learn(self, track: str, finish: float, game_length: float) -> None:
        length = finish
        if self.lengths.get(track) == round(length, 1):
            return
        self.lengths[track] = round(length, 1)
        log.line("acr", "stage length", f"{track}: {length:.1f} m (the game says {game_length:.1f} m)")
        if self.path is not None:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_text(json.dumps(self.lengths, indent=2, ensure_ascii=False), encoding="utf-8")
            except OSError as error:
                log.line("acr", "stage length", f"not saved: {error}")

    def update(self, values: dict, distance: float, now: float) -> dict:
        track, game_length, clock = values.get("track") or "", values.get("track_length_m"), values.get("lap_ms")
        back = self.distance is not None and distance < self.distance - NEW_STAGE_BACK_M
        restart = self.clock is not None and (clock is None or clock < self.clock - 1000)
        if track != self.track or back or restart:
            self._new_stage(track)
        self.distance = distance
        if self.length is None and game_length:
            self.length = self.lengths.get(track) or game_length
        length = self.length
        if clock != self.clock:                         # the clock ticked (or started)
            self.clock, self.tick_dist, self.tick_time = clock, distance, now
        elif (not self.finished and clock and self.tick_time is not None and now - self.tick_time >= FINISH_STILL_S
              and distance - self.tick_dist >= FINISH_ROLL_M):
            self.finished, self.finish_ms = True, clock
            self._learn(track, self.tick_dist, game_length or 0.0)
        if self.skip > 0 or not length:
            self.skip = max(0, self.skip - 1)
            pos = None
        else:
            pos = 1.0 if self.finished else round(min(1.0, max(0.0, distance / length)), 6)
        values["lap_pos"] = pos
        values["lap_progress"] = None if pos is None else round(pos, 4)
        values["track_length_m"] = round(length, 1) if length else None
        values["last_ms"] = self.finish_ms if self.finished else None
        values["session_id"] = f"acr-{round(length or 0)}"
        return values


def parse(physics: bytes, graphics: bytes, static: bytes) -> dict:
    """Raw shared memory bytes -> universal telemetry (core/telemetry.py)."""
    ph = Physics.from_buffer_copy(physics[:sizeof(Physics)])
    gr = Graphics.from_buffer_copy(graphics[:sizeof(Graphics)])
    st = Static.from_buffer_copy(static[:sizeof(Static)])
    rpm_max = st.maxRpm if st.maxRpm > 0 else max(0, ph.currentMaxRpm)
    rpm = max(0, ph.rpms)
    rpm_pct = min(1.2, rpm / rpm_max) if rpm_max else 0.0
    gear = ph.gear - 1                                   # ACC: 0 = R, 1 = N, 2 = 1st
    length = st.trackSplineLength
    x, _, z = gr.carCoordinates[0]                       # ACR writes only the player's car, in slot 0
    return {
        "status": "pause" if blank(ph) else "live",
        "car": text(st.carModel),
        "track": text(st.track),
        "gear": gear,
        "rpm": rpm,
        "rpm_max": rpm_max,
        "rpm_pct": round(max(0.0, rpm_pct), 4),
        "shift_up": rpm_pct >= SHIFT_PCT and gear > 0,
        "limiter": rpm_pct >= LIMITER_PCT,
        "speed_kmh": round(max(0.0, ph.speedKmh), 1),
        "gas": round(ph.gas, 3),
        "brake": round(ph.brake, 3),
        "tc_level": gr.TC if 0 <= gr.TC <= 20 else None,
        "tc_active": ph.tc > 0,
        "abs_level": gr.ABS if 0 <= gr.ABS <= 20 else None,
        "abs_active": ph.abs > 0,
        "brake_bias": round(ph.brakeBias, 4) if 0.2 < ph.brakeBias < 0.9 else None,
        "fuel_l": round(ph.fuel, 2) if ph.fuel > 0 else None,
        "fuel_max_l": round(st.maxFuel, 1) if st.maxFuel > 0 else None,
        "lap_ms": clock_ms(gr.currentTime),
        "last_ms": clock_ms(gr.lastTime),
        "lap_progress": round(min(1.0, max(0.0, gr.distanceTraveled / length)), 4) if length > 0 else None,
        # analysis page: one stage = one lap, progress from the distance along the stage
        "lap_pos": round(min(1.0, max(0.0, gr.distanceTraveled / length)), 6) if length > 0 else None,
        "track_length_m": round(length, 1) if length > 0 else None,
        "pos_x": round(x, 2) if (x or z) else None,
        "pos_y": round(z, 2) if (x or z) else None,
        "steer": round(max(-1.0, min(1.0, ph.steerAngle)), 3),
        "wheel_slip": slips(ph),                         # ACR has no lock flag: a locked wheel shows as slip -1
        **motion(ph),                                    # g forces, yaw rate, body slip, slip angles, wheels off
        "session_id": f"acr-{round(length)}",
        "air_c": celsius(ph.airTemp),
        "road_c": celsius(ph.roadTemp),
        **boost(ph.turboBoost, st.maxTurboBoost),       # boost page; no turbo = 0
    }


class Connector(telemetry.Connector):
    def __init__(self, game, cfg):
        super().__init__(game, cfg)
        self.blocks = None
        self.next_try = 0.0
        self.attached_at = 0.0
        self.last_packet, self.last_change = None, 0.0
        self.stale_s = cfg["telemetry"]["stale_s"]
        self.logged = False
        data = (cfg.get("analysis") or {}).get("data_dir")
        self.stage = Stage(Path(data) / "acr_stages.json" if data else None)

    def attach(self) -> bool:
        now = time.monotonic()
        if now < self.next_try:
            return False
        self.next_try = now + REOPEN_S
        if not winmem.process_running(*PROCESSES):       # the same block names belong to AC1 / ACC too
            return False
        blocks = []
        try:
            for tag, struct in ((PHYSICS_TAG, Physics), (GRAPHICS_TAG, Graphics), (STATIC_TAG, Static)):
                blocks.append(winmem.SharedMemory(tag, sizeof(struct)))
        except FileNotFoundError:
            for block in blocks:
                block.close()
            return False
        self.blocks, self.attached_at = blocks, now
        if not self.logged:
            log.line("acr", "shared memory", "attached to Local\\acpmf_* (acr.exe runs)")
            self.logged = True
        return True

    def read(self) -> dict | None:
        if self.blocks is None and not self.attach():
            return None
        physics, graphics, static = (block.read() for block in self.blocks)
        values = parse(physics, graphics, static)
        now = time.monotonic()
        gr = Graphics.from_buffer_copy(graphics[:sizeof(Graphics)])
        self.stage.update(values, gr.distanceTraveled, now)     # finish, learned length, stale first frames
        packet = physics[:4]
        if packet != self.last_packet:
            self.last_packet, self.last_change = packet, now
        values["connected"] = now - self.last_change < self.stale_s
        if not values["connected"] and now - self.attached_at > STALE_REOPEN_S:
            self.close()                                 # the game may have closed: check the process again
            self.next_try = 0.0
        return values

    def close(self) -> None:
        for block in self.blocks or ():
            block.close()
        self.blocks = None
