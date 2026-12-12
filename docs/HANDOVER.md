# Handover – local session on the Windows PC

For the next Claude session **on the owner's Windows PC** (ACE, Assetto Corsa Rally, iRacing, DiRT Rally 2.0, the iPad and the iPhone at hand). Written by the cloud sessions after the local session of 9 November 2026 (last update 18 November 2026: the car's motion for the AI coach, the coach's checks in Python, the AI DETAIL LOG switch, the analysis pipeline). Read this first, then [README.md](../README.md), [SPEC.md](SPEC.md), and as needed [ANALYSIS.md](ANALYSIS.md), [TRAINER.md](TRAINER.md) and the game notes ([ACE](ACE/NOTES.md), [ACR](ACR/NOTES.md), [IRACING](IRACING/NOTES.md), [DR2](DR2/NOTES.md)).

**The job for this session:** steps 1 and 1b.1–2 were done with the owner on 19 November 2026 (results below); go on with step 1b.3–5 (trainer facts, pipeline, coach with three laps and the AI DETAIL LOG on), then the open items.

**Done on 19 November 2026 (local, Toyota Supra MKIV, Brands Hatch):** the cleanup check (step 1) passed: GEAR + REV, DASH, all phone pages and ANALYSIS as before (lap 2:13.171, the game's 2:13.167), a 60 s recording with every field and no error in the log. The motion values (step 1b.1–2): every sign right, `slipAngle` in radians (fast corners front 3.2 / rear 3.1 / body slip 2.4 degrees), grip peaks realistic and a 7 g standing spike ignored. Open from it: the front slip angle reaches 40–50 degrees at big steering lock while the rear stays ~2 (ACE seems to add something there; the coach's balance is unreliable in slow corners), and `wheels_out` was only tried over a kerb (stays 0). Details: [ACE/NOTES.md](ACE/NOTES.md).

## Start

```
git pull
python -m unittest discover tests
python core\server.py --check
python core\server.py
```

All 130 tests must pass and `--check` must list five games (ace, acr, demo, dr2, iracing) with `Result OK`. Pages: `/Racing_Dashboard` (home), `/gear`, `/dash`, `/analysis`, `/boost`, `/grip`, `/tyres`, `/damage`, `/map`, `/Startup` (page names in any case); `/state` is the live frame, `/api/info` the dash map. An open page reloads itself when files in `ui/` change; **the bridge must be restarted after `git pull` and after every change to Python code** (the owner hit this twice: a bridge started before a commit serves the old fields). Log: `logs\racing-dashboard.log`.

`tools\ace_probe.py` is gone (see below): use `tools\live.py`. **Edit files with the Edit tool or Python (utf-8), never PowerShell Get-Content / Set-Content** (that broke the `°` in `rd.js` once; `tests/test_encoding.py` catches it).

## RADIO built (12 December 2026, local)

Spotify by the ignition ([RADIO.md](RADIO.md)): the RADIO page (phone, after STARTUP in the arrows) and a RADIO card on every DASH (on ACE and the demo in place of PIT LIMITER, owner); the RADIO switch is kept in `config/settings.json` and is off at first. Media keys and the Spotify window title (`core/radio.py`); the volume is Spotify's own in the Windows mixer (`core/appvolume.py`), so the car's sound stays (owner). The owner tried it in ACE: it works. **To try in the game**: with ACE in front, the switch on, Spotify open: ignition on plays, a stall and ignition off pause, next / previous / volume work; the log has `radio | auto | ...` lines.

## Assetto Corsa Rally: phase 0 done (29 November 2026, local, before the first drive)

The owner wants ACR to work next (downloading it). Concept agreed: phase 0 fixes before the first drive, phase 1 the first drive step by step, phase 2 rally-specific pages (a STAGE page with a live gap to the best run, TYRES with ACR values, the stage map, the coach for stages; mockups first). Research (jixy2012/acr-telemetry and others, in [ACR/NOTES.md](ACR/NOTES.md)): no finish flag, a wrong stage length on some stages, the physics page all zeros while the car stands, a stale first frame; no damage, lights, wipers or shift signal.

Phase 0 (`games/acr/connector.py`, class `Stage`, tests in `tests/test_acr.py`): the finish where the stage clock stops while the car rolls on 20 m; the stage length learned from the finish distance and kept in `data/acr_stages.json`, used from the next start of that stage; no position for the first 3 frames of a new stage; `python tools\live.py stage` watches it. **Not checked in the game yet**: the first drive is phase 1 (the checklist in [ACR/NOTES.md](ACR/NOTES.md) "To check in the game"), including whether standing at the start line shows as a pause.

## What the cloud session of 18 November added: the car's motion for the AI coach

The owner wants a coach that works on any track and car, so **no fixed phases, scenarios or thresholds in the code** (owner): the bridge records more and sends clean measurements, the AI decides, and the prompt is fine-tuned with real answers. What each game offers, what was chosen and what was left out: [COACHING.md](COACHING.md).

- New fields `g_lat`, `g_long`, `yaw_rate`, `body_slip`, `slip_angle` (per wheel), `wheels_out`; ACE and ACR from the Kunos physics page (`kunos.motion`), iRacing from `LatAccel` / `LongAccel` / `YawRate` / `VelocityX` / `VelocityY` / `PlayerTrackSurface`, DR2 g forces only; the demo car simulates them.
- The recorder writes them with every sample (`ga`, `gl`, `yaw`, `bs`, `sa`, `sr`, `out`; `sr` is the existing `wheel_slip`), adds 9 columns to the section rows and keeps the car's grip peaks per run (`limits` in `/api/analysis`).
- The trainer's trace gets grip % (combined g against the car's own peak), balance (front minus rear slip angle), front and rear slip %; the facts get the largest body slip and the metres with wheels off; the prompt explains them and has a grip-and-balance fundamental and the categories GRIP, BALANCE.
- `tools/live.py motion` watches them; the check after `--record` tests their signs against braking, throttle and steering and the slip angle unit.
- **Nothing of this is checked in a game yet**: signs and units are the usual conventions of each game's documentation.
- **The coach's checks in Python** (`core/coach.py`, owner: the evaluation is not left to the AI): for every section the lap has driven through, G1–G6 (good driving: yes / partly / no) and 22 room-to-improve checks (B braking, E entry, M middle, X exit, L limits and aids) with how clearly, where, what was seen and a rough time (at most half of what was lost against BEST there, never more than 0.3 s). Gentle by design, every limit relative to the car (grip against its own peak at that speed). The AI gets them as `checks` and `lap_checks` and is told to build its tips on them; `python tools\live.py --coach` and `GET /api/coach` show them without any AI. The limits are constants at the top of `core/coach.py`.

## What the cloud cleanup session changed (`46c453a`)

Nothing the pages show should be different. It was tested with the unit tests and the demo car only, so the game has to confirm it.

| Removed | Why | What could show up in the game if it was wrong |
| --- | --- | --- |
| Eight telemetry fields: `max_gears`, `shift_down`, `clutch`, `lap`, `position`, `cars`, `best_ms`, `delta_ms` (model, all five connectors, tests, docs) | nothing read them since the BUTTONS page went | a page or card that shows "-" or nothing where it had a value; an error in `logs\racing-dashboard.log` |
| The ACE connector's `ace \| raw` change log (`watched`, `changes`) | a debug log; it parsed the graphics page a second time on every read; ACE does not publish the light / wiper stages it was written to find | nothing: the log just no longer has `ace \| raw` lines |
| `tools\ace_probe.py` | ACE only, its questions are answered; `tools\live.py` covers every game | – |
| In `ui/js/rd.js`: the body classes `rd-stale`, `rd-shift`, `rd-limiter`, `rd-pit`, `rd-tc`, `rd-abs`, the `data-rd-on` binding, `RD.checks`, the `bias` / `fuel` formats, the rev lights' `data-early` option and their `shift` / `limiter` classes, the `RD.start` options | no style or page used them | **rev lights**: they must still fill from 88 % of the shift point, the red pair at the game's shift signal, the screen dark red then, bright red flashing on the limiter |

Also: the dash map check now knows the tyre card's score keys (`core_score`, `surface_score`, `brake_score`); a misspelt field name there is logged and the card left out. The ACE notes have a "checked in the game" and a "still to check" list; `docs/ACE/KEYS.md` no longer points to the removed log lines.

## Live debugging: pull the data while the owner drives

Keep the bridge running in one window and use a second one. The tools only read.

| Command | What it shows |
| --- | --- |
| `python tools\live.py` | the basic values five times a second, from the bridge's `/state` (every game) |
| `python tools\live.py grip` | a preset: `basic`, `grip`, `boost`, `revs`, `aids`, `tyres`, `car`, `analysis` |
| `python tools\live.py car --changes` | a line only when a value changes (lights, wipers, levels, lamps) |
| `python tools\live.py --fields rpm,boost_bar,gas` | any fields |
| `python tools\live.py --once` | the whole frame once as JSON |
| `python tools\live.py --record 90` | records every frame for 90 s to `logs\live-<game>-<date_time>.jsonl` and checks it: slip sign and GRIP stages, the slip where ABS / TC start, shift rpm and limiter per gear, boost range, min .. max of every field; "!!" marks a problem |
| `python tools\live.py --check last` | the check again for the newest recording |
| `python tools\analysis_check.py --last 1` | the laps the analysis recorder wrote |

One question per recording ("three hard stops with ABS off"). To find an unknown game value, write a throw-away script that records the raw shared memory once a second while the owner does one thing (a burnout, a crash, a reset to the pits) and list the fields that change with it; that found the tyre scores and the damage and ruled out wear. Do not commit such scripts.

## Test plan, in this order

### 1. After the cleanup: ten minutes with ACE (do this first)

1. `git pull`, restart the bridge, reload nothing by hand (the pages reload themselves). The log must show `ace | shared memory | game ..., layout ...` and no `read error`.
2. **GEAR + REV** on the iPhone: the gear, the speed, the rev lights up to the shift point, the red screen at the shift signal, the flashing on the limiter. In the pause menu the gear shows E with the chip NO NEW DATA FROM THE GAME.
3. **DASH** on the iPad: every card has its value; TC − / + changes the car and the card; TC / ABS turn amber while they work; the TYRES card has colours; FUEL shows litres and laps left.
4. **The phone pages** with the arrows: BOOST, GRIP, TYRES, DAMAGE, MAP, STARTUP each show what they showed before.
5. **ANALYSIS**: drive two laps; the lap time appears and matches the game's; `python tools\analysis_check.py --last 1` has no "!!". The AI TRAINER button answers.
6. `python tools\live.py --record 60` during a lap: the check prints without "!!" (it lists every field: none of the eight removed ones should be missed by anything).

### 1b. The new motion values with ACE (right after step 1)

0. Settings → **AI DETAIL LOG → ON** first: without it the laps hold no motion values and no rpm (off is the default, to keep the lap files small).
1. `python tools\live.py motion` while driving: `g_lat`, `g_long`, `yaw_rate`, `body_slip`, `slip_angle`, `wheels_out` must move with the car.
2. `python tools\live.py --record 90`: hard stops, full throttle out of slow corners, corners both left and right, two wheels over a kerb. The MOTION part of the check must say "sign OK" for each line and a slip angle of a few degrees. A flipped sign: change it in `kunos.motion` (`core/kunos.py`, shared with ACR) and the expected values in `tests/test_ace.py`; slip angles around 0.05: set `SLIP_ANGLE_RAD = False`. The check relies on the steering sign (+ = right), which is itself not confirmed: if every sign looks flipped, check the steering first.
3. Ask the AI TRAINER on a lap recorded after `git pull` and read the facts sent (`data\trainer.jsonl`, field `data`): the trace has 10 columns, `car_limits_g` is there.
4. The analysis pipeline: with the detail log on, drive a few laps, `python tools\live.py --pipeline` (laps, samples, `missing_fields`: which `detail` values ACE really fills), then `--finalize` and look at `data\sessions\...\session.json` and `corners.json`. Check the units of the `detail` values (pitch / roll radians? ride height and suspension travel metres? wheel load and fx / fy newtons?) and whether the phases and labels in `samples.csv` match the owner's driving; calibrate in `config\analysis.toml`.
5. `python tools\live.py --coach` after a few laps: ask the owner whether the yes / no of each section matches how the corner felt. A check that fires too often or too harshly: loosen its constant in `core/coach.py` (and its test in `tests/test_coach.py`); write down what was changed and why in [COACHING.md](COACHING.md) section 7.

If something is off after the cleanup, compare with the commit before it (`git diff 06b1135 46c453a -- <file>`) and fix forward.

### 2. The open items with ACE

- **A new DASH card**: the owner said "introduce one completely new" card but never said what it should show. Ask; then mockups first.
- **MAP on a track the page has not seen yet**: first lap not zoomed and filling in; after a lap fitted and still.
- **DAMAGE on the iPhone after a crash** (front, rear, both sides; a suspension hit).
- **GRIP**: the owner's feel for the calm colours and the 4 / 7 / 15 / 40 % stages; one recording with ABS and TC on (only 5–6 starts were seen): `python tools\live.py --record 120`, read "slip when it starts" under ABS / TC.
- **AI trainer**: three clean laps, save the bests, ask for the whole track and one section; read the facts sent with each answer (`data\trainer.jsonl`, field `data`) before changing the prompt (`core/trainer.py`, [TRAINER.md](TRAINER.md)).
- **Still to check in ACE** ([ACE/NOTES.md](ACE/NOTES.md)): the `status` numbers for pause and replay, `session_id` across sessions, the player's slot with other cars on track, PERFORMANCE − / + (Num3 / Num6).

### 3. First drives in Assetto Corsa Rally, iRacing, DiRT Rally 2.0 (never run against the games)

For each: GAME → the game, then `python tools\live.py` (do the values follow the car?), `python tools\live.py grip` (slip: ACR `slipRatio`, DR2 wheel speeds; iRacing has none and GRIP says so), `python tools\live.py --record 120` over one stage or a few laps, then `python tools\analysis_check.py --last 1`. The questions per game are in its NOTES:

- **ACR**: attaches only while `acr.exe` runs (log `acr | shared memory | attached ...`); the stage start and end on the analysis page; the slip sign; pause detection; bind the proposed keys. ACR damage and tyre scores are not read yet (it uses the same Kunos physics page as ACE).
- **iRacing**: the process name `iRacingSim64DX11.exe` for the keys; brake bias and engine map per car; the map direction (`VelocityY` sign) and the steering sign; `ManifoldPress` taken as absolute bar (boost = value − 1.013): unconfirmed.
- **DR2**: switch UDP on in the XML once ([DR2/NOTES.md](DR2/NOTES.md)); wheel speeds in m/s (part throttle on a straight must leave GRIP grey); stage start and end.

## What the sessions before did (newest first)

| Commit | What |
| --- | --- |
| this one | the **analysis pipeline** ([PIPELINE.md](PIPELINE.md), the owner's proposal from another session): a background worker (queue + thread, never blocks) analyses every sample while the AI DETAIL LOG is on: derived values, phase, corner, Good / Potential / Bad with reasons; live labels after each lap, final relabelling at the session end or on demand; `data/sessions/.../samples.csv`, `laps.json`, `corners.json`, `session.json`, `README.md`. Thresholds in `config/analysis.default.toml` (+ local `config/analysis.toml`); CSV and TOML instead of Parquet and YAML (standard library only). ACE fills a new `detail` block (clutch, torque, pitch, roll, ride height, wheel loads, fx / fy, suspension travel, kerb vibration, engine brake, TC / ABS strength, tyre wear, delta, steering degrees). `tools/live.py --pipeline` / `--finalize` |
| `67367bf` | the **AI DETAIL LOG** switch (settings, all devices, off by default): off, the laps keep only what the pages show (about 40 % smaller, no rpm, no motion values, no grip peaks); on, everything for the AI trainer and the coach's checks. `[analysis] ai_detail` in the config is the start value, the switch is remembered in `config/settings.json`. The server test no longer writes the owner's own `config/settings.json` |
| `9adc1f7` | the coach's checks in Python (above) |
| `5665d1d` | the list of value combinations (COACHING.md section 7) |
| `53e82b9` | the car's motion for the AI coach (above) |
| `138abef` | `docs/COACHING.md`, first as a proposal with phases and scenarios in code; replaced by the owner's decision above |
| `46c453a` | the cloud cleanup (above) |
| `06b1135` | Encoding test fixed (it matched its own docstring once tracked), the handover |
| `89fdf10` | **Broken characters**: a PowerShell edit had put a stray A-circumflex before every `°` in `ui/js/rd.js` (tyre tiles showed it after the temperature); restored, byte-order marks removed from seven files, new `tests/test_encoding.py`. **Edit files with the Edit tool or Python (utf-8), never PowerShell Get-Content / Set-Content** |
| `156b6a6` | **MAP** draws the track itself from the live position (1000 pieces by `lap_pos`, kept per track in the browser, seeded from the analysis outline); first lap at least track length / 3.2 wide so a straight does not fill the screen; fitted once 95 % is known |
| `61455d0` | **DAMAGE** page (car from above like the ACE HUD: body = overall damage, bands for nose / flanks / tail with thin dividing lines, a small shock absorber per wheel) and **MAP** page; fields `damage_body`, `damage_suspension` (ACE `car_damage[9]`, checked with front, rear, left and right hits) |
| `f602b00` | **TYRES** page: the DASH tyres card on its own for the phone; the tyre view moved to `RD.tyreView` in `rd.js`, shared by both; Y in the segment font |
| `d283a2a`, `6d8026f` | **TYRES card like the ACE HUD**: tile coloured by ACE's core temperature score, a frame around it by the surface score, brake bars by the brake score (fields `tyre_core_score`, `tyre_surface_score`, `brake_score`). First built as a pressure frame: wrong, the HUD frame is green in the pits where the pressure score is 0.33 |
| `e26eff8` | **Page arrows** on the phone pages (bottom corners, round again); HOME, DASH, ANALYSIS have none |
| `90daaaa` | BOOST ignores ACE's `max_turbo_boost` (157 in the Camaro ZL1 blew up the scale); the gauge never passes 5 bar |
| `77a56d3` | GRIP: calm colours (stages 1–3 fade 0.15 s, hold 0.3 s per step down), stage 4 flashes and goes at once |
| `00a9054` | **STARTUP** page: IGN and ENGINE START STOP buttons like a modern road car's, same actions as the DASH ignition card |
| `1bce3d6` | GRIP stages 4 / 7 / 15 / 40 % from an ACE drive; BOOST without a turbo check; `tools/live.py` on 127.0.0.1 (localhost cost 2 s per frame on Windows) |

## Where things stand

| Part | State |
| --- | --- |
| Bridge, GEAR + REV, DASH, home | in daily use with ACE |
| GEAR + REV rev lights and red screen | verified in ACE: shift signal and limiter flag come from the game |
| Analysis page, AI trainer | verified with ACE; trainer answers with the rewritten prompt not judged yet |
| GRIP | **checked in ACE** (M4 GT3 Evo): slip sign, lock flag never set, ABS / TC start at 6–7 % slip; calm colours built, the owner's feel on the iPhone still open |
| BOOST | **checked in ACE** (M4 GT3 Evo: bar, up to 1.69; Camaro ZL1) |
| TYRES card and page | **checked in ACE** (Camaro ZL1): core / surface / brake scores like the HUD, the owner confirmed the frame works |
| DAMAGE | **checked in ACE** (Camaro ZL1, all four sides); the page itself seen by the owner in mockups, not yet after a crash on the iPhone |
| MAP | checked live at Brands Hatch after the fix; the first-lap behaviour (no zoom) only checked in code, not on a new track |
| STARTUP | works with ACE (owner: "that works well") |
| Assetto Corsa Rally, iRacing, DiRT Rally 2.0 | **never run against the games** |

## Open, in the owner's order of interest

1. The cleanup check in ACE: **done 19 November 2026**, nothing broken.
2. The motion values in ACE: signs and units **done 19 November 2026**; still open: the front slip angle at big steering lock, `wheels_out` off the track, then test plan 1b.3–5 (trainer facts, pipeline, coach) and fine-tuning the AI coach with real answers ([COACHING.md](COACHING.md) section 7).
3. A new DASH card: ask the owner what it should show.
4. MAP on a new track, DAMAGE after a crash, GRIP feel and a recording with ABS / TC on, AI trainer quality (test plan 2).
5. First drives in ACR, iRacing, DR2 (test plan 3).
6. ChatGPT / Gemini / Ollama in the trainer: never called for real, **not planned to be confirmed** (the owner uses Claude only). Leave the code.
7. A LICENSE file for the public repository (the owner's decision; MIT suggested).
8. Ideas: lap picker after the session, two-page dash box, names for light / wiper stages, flags, a clearer "no API credits" message, MAP turned 90° in portrait for wide tracks (offered, not asked for), more games ([ASSISTS.md](ASSISTS.md)).

## Mockups on the PC

Headless rendering that worked (Edge on Windows, the same idea with Chromium): put each page in an `<iframe>` inside one composite HTML file (844 × 390 landscape, 390 × 844 portrait, scaled with `transform`), and screenshot the composite with `--headless=new --virtual-time-budget=5000 --screenshot`. Loading a page directly hangs on its live stream (EventSource); inside an iframe it renders. CSS transitions are caught half way in such a render, so a mockup can show washed-out colours where the real page does not. A second bridge for mockups: start the demo game on its own port with `server.recorder = recorder.Recorder(<a scratch folder>, 30, 250.0, log=server.log.line)` so the analysis and map pages have data, and never write into `data/`.

## Findings from the real data (ACE 0.9.1)

- Porsche 992 GT3 R: shift signal ~9,000–9,040 rpm, limiter flag from ~9,070–9,120, `gear_rpm_window` always 1.0.
- BMW M4 GT3 Evo: `turbo_boost` 0 .. 1.69 bar; `max_turbo_boost` 0; `turbo_boost_level` 0 or 1 (no turbo flag). `slipRatio` negative braking, positive wheelspin, −1 locked; tyre `lock` never set; ABS starts at ~6.4 % slip, TC at ~7.1 %.
- Chevrolet Camaro ZL1: `max_turbo_boost` 157.4 at 0.39 bar boost (not used). Tyre scores: `tyre_normalized_temperature_core` 1.0 = fine .. 2.0 = too hot (goes with `tyre_temperature_c`), left / centre / right the surface (2.0 in burnouts), never below 1.0; `tyre_normalized_pressure` 0.33 at 26 psi, 1.0 from 28 psi (not used); `brake_normalized_temperature` 0 to 150 C, 1.0 at 400 C, still 1.0 at 515 C. **Tyre wear is not published** (physics `tyreWear` 0, nothing else found byte by byte). Damage: graphics `car_damage[9]` = front, rear, left, right, centre, suspension FL, FR, RL, RR (0 .. 1), physics `carDamage` the same unscaled.
- Toyota GR86: no turbo, all turbo values 0. Lights / wipers stages are not published.

## How it works (where to look)

- **Connectors** `games/<id>/connector.py` translate a game into `core/telemetry.py` `FIELDS`; `game.toml` (window, keys), `dash.toml` (dash box cards). Kunos' physics page and `boost()` in `core/kunos.py`.
- **Pages** `ui/*.html`, shared code `ui/js/rd.js` (stream, formats, widgets, rev lights, the tyre view `RD.tyreView`, page arrows `RD.CYCLE`, settings, styles), `ui/js/seg14.js` (14-segment SVG), one script per page (`dashbox.js`, `analysis.js`, `boost.js`, `grip.js`, `tyres.js`, `damage.js`, `map.js`, `startup.js`); styles `ui/styles/<page>/<style>.css`. A page that needs a game's action or field names takes them from its dash map in `/api/info` (STARTUP, TYRES, GRIP).
- **Recorder** `core/recorder.py`, **AI trainer** `core/trainer.py`; file formats in [SPEC.md](SPEC.md#analysis).
- **Tools** `tools/live.py` (watch, record, check any game from the running bridge) and `tools/analysis_check.py` (the recorded laps): see "Live debugging" above; both are still needed for the first drives in ACR, iRacing and DR2.

## Known limitations (tell the owner if they come up)

- After the session, red is always the last lap and blue the one before; no lap picker. UNDO does not bring the offer back into REVIEW. KEEP BASELINES ONLY deletes the lap files.
- A different track length in another session changes the section count. DR2: two cars with the same gear count, redline and idle share one name.
- iRacing: the map is dead-reckoned (drift within a lap); ACR: stage start / end detection unproven.
- MAP keeps a track per browser: another phone draws it again (or takes the analysis outline).

## Decisions the owner made (keep them)

- Universal UI, one folder per game; UI in `ui/` (plain HTML / CSS / JS); Python standard library only. Every game gets every page; a page a game cannot fill says so in the chip.
- **Phone pages** (GEAR + REV, BOOST, GRIP, TYRES, DAMAGE, MAP, STARTUP, RADIO) share one look: a light grey frame, the page name in yellow 14-segment letters in its top line, faint page arrows in the bottom corners (round again, in that order). HOME, DASH, ANALYSIS are not in the cycle.
- RADIO (owner, 12 December 2026): phone page and DASH card (on ACE and the demo in place of PIT LIMITER); media keys, no Spotify account; Spotify's own volume, the game's sound stays; like a car's radio: music 0.5 s after the ignition, fading in; the sound cut while the starter cranks and back 1 s after the catch; a stall changes nothing; ignition off pauses, and so does going back to the menus (NOT ON TRACK) or closing the game after driving, so the next session starts paused; a saved ON / OFF switch, off = nothing happens. **To check in ACE**: whether the rpm rises above 30 while the starter cranks (`python tools\live.py --fields ignition,engine_running,rpm` while pressing START); if not, the cut starts only when the engine catches.
- GEAR + REV: yellow 14-segment gear, 8 rev lights from 88 % of the game's shift point; red pair and dark red screen at the game's shift signal; **bright red flashing only on the game's limiter flag — a simple rule by flags, no rule per car**; SPEED small below; E for errors with a chip.
- BOOST: a gauge; BAR under the hub, the value with one decimal below; VACUUM in iRacing; **no check whether a car has a turbo** – the gauge is always drawn and stays at 0 ("don't make it too complicated"); ACE's maximum is not used.
- GRIP: four tiles, colour only; braking yellow → red, wheelspin light blue → purple; stages 4 / 7 / 15 / 40 % for every car; **stage 4 flashes** and comes and goes at once, stages 1–3 fade 0.15 s and hold 0.3 s per step down ("informed, not disturbed"); ABS / TC setting only.
- TYRES (card and page): like the ACE HUD – tile by the core temperature score, frame by the surface score, brake bar by the brake score; no wear bar (ACE does not send it).
- DAMAGE: the car from above like the ACE HUD (sports car, no wheels), body = overall damage, bands for nose / flanks / tail with thin dividing lines, a small shock absorber per wheel (not a zigzag); light grey none → yellow → orange → red.
- MAP: the whole track fitted to the screen, not zoomed, red dot, start / finish line.
- STARTUP (`/Startup`): IGN and ENGINE START STOP like a modern road car's (dark brushed metal, chrome bezels, glass caps, white text); state by light only (IGN amber, START red ready / green running); same actions as the DASH ignition card.
- No BUTTONS page; the DASH and STARTUP send keys.
- Settings button top right on every page; home page `/Racing_Dashboard` (flight sim dashboards share the address); on a tablet in landscape every page starts 26 px lower.
- DASH (iPad): cards, same layout for every car of a game; greyed cards for what a car lacks; values read back from the game; TC / ABS / ESC amber while active; ACE: IGNITION held, WIPERS as a latch, engine map from 1, PERFORMANCE, no key on Comma.
- ANALYSIS ([ANALYSIS.md](ANALYSIS.md)) and AI TRAINER ([TRAINER.md](TRAINER.md)) as described there; trainer only on a tap, FAST / BEST (Claude Haiku 5.5 medium / Opus 5.5 high), up to 9 tips, English.
- ANALYSIS PIPELINE (owner's proposal, 18 November 2026): every sample analysed in the background and saved per session for an AI; never blocks the bridge; all thresholds in a config file as starting values; rules off for fields a game does not send; focus on driving skill, not setup or weather.
- AI DETAIL LOG: off by default; the detail (rpm, the car's motion) is recorded only when the owner switches it on (owner: keep the log small and the work light when it is not needed).
- AI COACH ([COACHING.md](COACHING.md), 18 November 2026): it must work on many tracks and cars, so **no fixed phases, scenarios or thresholds in the code**; the bridge records the car's motion (especially grip and slip) and sends the relevant measurements relative to the car's own limits, without overwhelming the AI; the analysis and feedback are fine-tuned afterwards with real answers.

## Working with the owner

- Short messages, mostly English, sometimes German, often with typos; reply short and plain in their language.
- **Commit and push only when the owner says so**; commit to `main`, end commit messages with the Co-Authored-By line. The only other branch is one work-in-progress branch for a prototype the owner has not approved yet.
- For visual changes: **show PNG mockups first**, then build; expect two or three rounds ("looks cheap", "darker", "like the game"). When the owner sends a game screenshot, copy its layout closely. For bigger features a short interview first (3–4 multiple-choice questions).
- Keep README, SPEC, the game notes and tests in step with every change; no personal data in commits; no emoji in the UI. **Never ask for or handle the owner's API key.**
- Check against the game with the tools above before changing code, and write what the game really sends into its NOTES (the field table and the checked / still-to-check lists). Before the session ends, rewrite this file for the next session (say whether it is for a cloud or a local one, what it can and cannot do, and which in-game checks are left).
