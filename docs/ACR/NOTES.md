# Assetto Corsa Rally – Notes

How the dashboard reads Assetto Corsa Rally (ACR, Early Access, written for 0.6, version 0.7 out since 19 November 2026; Unreal Engine 5) and what is still to be checked in the game. Connector: `games/acr/connector.py`; keys and window: `games/acr/game.toml`; dash box: `games/acr/dash.toml`. Built in November 2026 from the notes and code of tools that read ACR; **not run against the game yet**.

## Reading: shared memory (ACC layout)

ACR does **not** use the Assetto Corsa EVO layout. It publishes the classic Kunos blocks with the **ACC** structs (UTF-16 strings, 4-byte alignment): `Local\acpmf_physics` (800 bytes, the physics page shared with ACE, `core/kunos.py`), `Local\acpmf_graphics`, `Local\acpmf_static`. Kunos has published no ACR documentation; the notes come from SimHub (ACR support since 9.10.9, November 2025), [live-telemetry-evo](https://github.com/albertowd/live-telemetry-evo), [acr-overlay](https://github.com/FlorentDChamps/acr-overlay), [MarvinsAIRA](https://github.com/mherbold/MarvinsAIRARefactored), [ZTMZ Pacenote](https://github.com/strawhatboy/ztmz_pacenote), [nobonobo/ac-telemetry](https://github.com/nobonobo/ac-telemetry), [acr_telemetry](https://github.com/decnet100/acr_telemetry), [PacenotePal](https://github.com/Koenvh1/PacenotePal) and [jixy2012/acr-telemetry](https://github.com/jixy2012/acr-telemetry) (a logger with 123 ACR channels and a documented finish detection; the most detailed source, read 29 November 2026).

AC1 and ACC publish the **same block names**, so the connector attaches only while `acr.exe` runs (`winmem.process_running`); otherwise it would read another game's data with the wrong layout.

**Finish detection** (`Stage` in `games/acr/connector.py`, from jixy2012/acr-telemetry): ACR has no finish flag. At the flying finish the stage clock stops while the car rolls on, and the distance keeps growing (125–290 m roll-out seen); in a pause the clock and the distance stop together. So the finish is where the clock has stood for 0.3 s while the distance grew 20 m from its last tick; the finish distance is the distance at that last tick. A new stage: another stage name, the clock empty or back to an earlier time, or the distance back by 200 m.

ACR fills only part of the pages: physics (pedals, gear, rpm, speed, steering, brake bias, fuel, temperatures in **Kelvin**, current max rpm at byte 588), graphics (the stage clock **as text** `mm:ss.fff`, the distance along the stage, the player's world position in slot 0, TC and ABS levels) and static (car, stage name in the game's language, stage length `trackSplineLength`). Status, session, laps, flags, damage, handbrake, lights and wipers stay empty. In the pause menu the physics page is blanked (or frozen) while its packet counter runs on; on the results screen the graphics page freezes.

### Field mapping

| Universal | ACR source | Note |
| --- | --- | --- |
| `status` | physics | `pause` when the physics page is blank (rpm, gear, speed and pedals all 0), else `live`; the graphics status is not used (ACR writes AC_OFF while driving) |
| `car`, `track` | static `carModel`, `track` | the stage name is in the game's language |
| `gear` | physics `gear` − 1 | ACC: 0 = R, 1 = N, 2 = 1st |
| `rpm`, `rpm_max`, `rpm_pct` | physics `rpms`; static `maxRpm`, else physics `currentMaxRpm` | |
| `shift_up`, `limiter` | – | ACR sends no shift signal: from 94 % / 99 % of max rpm |
| `speed_kmh`, `gas`, `brake` | physics | |
| `tc_level`, `abs_level` | graphics `TC`, `ABS` | adjustable on newer cars only |
| `tc_active`, `abs_active` | physics `tc`, `abs` (above 0) | **to check** (sources disagree) |
| `brake_bias` | physics `brakeBias` | front share |
| `fuel_l`, `fuel_max_l` | physics `fuel`, static `maxFuel` | ACR models no fuel use (0.2) |
| `lap_ms` | graphics `currentTime` (text) | the stage clock; the integer clocks (`iCurrentTime`) and `lastTime`, `bestTime`, `split`, `completedLaps`, `currentSectorIndex`, `normalizedCarPosition` stay empty in ACR |
| `last_ms` | the stage clock where it stopped at the finish (`Stage` in the connector) | ACR has no finish flag and no last-stage time |
| `lap_pos`, `lap_progress`, `track_length_m` | graphics `distanceTraveled` / the stage length | one stage = one lap. The stage length is the game's `trackSplineLength` until the stage has been finished once, then the finish distance, kept per stage in `data/acr_stages.json` (ACR reports another stage's length on some stages: 10,773.6 m for the 5.4 km Greece New Loutraki). From the finish until the next stage starts the position is 1.0, so the analysis page ends the stage. The first 3 frames of a new stage give no position (they may still hold the last stage's distance) |
| `pos_x`, `pos_y` | graphics `carCoordinates[0]` x and z | |
| `steer` | physics `steerAngle` | −1 left … 1 right |
| `wheel_slip` | physics `slipRatio[4]` | GRIP page; ACR has no lock flag (a locked wheel shows as −1); **to check** whether ACR fills it |
| `g_lat`, `g_long`, `yaw_rate`, `body_slip`, `slip_angle`, `wheels_out` | the Kunos physics page as in ACE (`kunos.motion`) | analysis and AI trainer; **to check** whether ACR fills them, their signs and the slip angle unit |
| `session_id` | `acr-<stage length>` | a new stage (or a newly learned length) starts a new analysis run with the right sections |
| `air_c`, `road_c` | physics `airTemp`, `roadTemp` | Kelvin → °C |

### To check in the game

- [ ] The connector attaches (log `acr | shared memory | attached ...`) and the values follow the car; the process name (`acr.exe`).
- [ ] One complete stage: `python tools\live.py stage` while driving (the clock runs, the position climbs, at the finish `last_ms` gets the stage time and the position 1.0), the log line `acr | stage length | ...`, then `python tools\analysis_check.py --last 1` (the stage counts, its time matches the game's). Drive the same stage twice: the second run uses the learned length.
- [ ] **Standing still versus pause**: the physics page reads all zeros whenever the car stands (also at the start line before the countdown), so the connector may report a pause there (GEAR shows E). If so, find a value that runs on while standing (the graphics `packetId`, the clock text, the tyre pressures) and use it for the pause test.
- [ ] Version 0.7: anything changed in the shared memory (the layout check is the values following the car).
- [ ] `tc_active` / `abs_active` and the TC / ABS levels on a car that has them.
- [ ] The pause detection (blank physics) and the map orientation.
- [ ] GRIP: `slipRatio` filled, its sign (braking = negative).
- [ ] The motion values: filled, signs, slip angle unit (`python tools/live.py --record 90`).

## Controlling: keypresses

ACR's keyboard defaults are not documented, so every key is a proposal to bind once in the game (Options → Controls). The game's bindable actions (read from its input settings by d200x-button-box): IncreaseTc / DecreaseTc, IncreaseAbs / DecreaseAbs (newer cars), brake bias increments, CycleLights, CycleWipers, StartStopEngine (one action, no separate ignition and starter), Respawn (works only with Free Practice → Session Settings → "Manual Respawn" on), Pause.

| ACR action | Dashboard button | Key (proposal) |
| --- | --- | --- |
| DecreaseTc / IncreaseTc | TC − / + | `Num7` / `Num8` |
| DecreaseAbs / IncreaseAbs | ABS − / + | `Num1` / `Num2` |
| Brake bias rear / front | BRAKE BIAS | `NumDivide` / `NumMultiply` |
| CycleLights | LIGHTS | `Num9` |
| CycleWipers | WIPERS | `U` |
| StartStopEngine | ENGINE | `I` |
| Respawn | RECOVER (held 1 s) | `R` |

## Dash box

TC and ABS (amber while working; greyed on cars without them), BRAKE BIAS, STAGE TIME, STAGE (progress in % with a bar), SPEED, LIGHTS, WIPERS, ENGINE (start / stop), RECOVER (held 1 s so it cannot be hit by accident).
