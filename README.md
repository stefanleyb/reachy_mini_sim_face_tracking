# Face tracking in the MuJoCo simulator (2026-12-05)

Question from the owner: can we test face tracking and "turn towards the
person" in Pollen's simulator before using the robot?

**Answer (updated the same evening): yes, with one correction.** The first
attempt failed; the owner suspected the picture position was measured from
the wrong reference point (a corner instead of the centre). That was it.
With the correction (`FIX_SIM_K=1`) Pollen's tracking works as designed, and
sections B-D of the robot test list were rehearsed with our layer: all as
planned (results below).

## What was searched first

Nobody seems to have done this. Nothing in Pollen's documentation (the
simulation page only covers scenes), and no issue or pull request on
pollen-robotics/reachy_mini about face tracking in simulation. One public
project (metahubaifeel/reachy-mini-face-tracking) tests its own control law
in a plain numerical simulation, not in MuJoCo.

## What was found (daemon 1.15.1; still true on Pollen's main, 2026-12-05)

1. **The simulator never runs face tracking.** Only the robot's control
   loop calls `step_head_tracking()`; MuJoCo's loop does not. Tracking can be
   "enabled" in simulation, but nothing happens.
2. **Headless simulation never renders the head camera.** The camera
   rendering thread starts only with the 3D window (which on a Mac needs
   `mjpython`). With `--headless` there are no camera frames at all.
3. **The simulated camera's numbers do not match its picture.** The model's
   `eye_camera` is 80° tall at 1280x720, so its focal length is about
   429 px (same across and down). Pollen's `MujocoCameraSpecs.K` uses
   1280 and 720.
4. **Root cause of the runaway (found 2026-12-05):** the tracker shrinks
   frames to 320x180 and rescales the camera numbers with
   `intrinsics_for_size()`, which assumes they were measured on the real
   sensor (3840x2592). The simulator's numbers are written for 1280x720, so
   after rescaling the tracker believes the picture's centre is at pixel
   (53, 25), near the top-left corner, and drives the face there. Fix (in
   the launcher only): express the sim camera at the sensor size
   (`FIX_SIM_K=1`). The face then ends centred left-right and about 15°
   above centre: that is Pollen's deliberate 15° downward aim
   (`_TRACKING_PITCH_TRIM_RAD`, "feels better" and helps the microphones).

   History of the first attempt, before the cause was found:
4b. **With 1-3 worked around, stock tracking still ran away.** With the
   portrait straight ahead, the head turns about 30-60° sideways and 30-40°
   up/down and stays there, with or without our layer, and with the camera
   numbers corrected. A remaining mismatch, probably how the camera is
   mounted in the simulated head versus what the tracking maths assumes, is
   not identified.
   Checked with what the camera sees (`SNAP_EVERY_S=1` saves the camera
   picture and pose every second in `frames/`): at rest the portrait is
   centred in the picture and within 3° of the camera's line of sight (the
   panel is placed for the camera, ~23 cm up, not the body). Once tracking
   starts, the first sighting (face almost centred) sends the camera about
   36° down and 13° right; then the tracker reports the face correctly at
   the top left of the picture (x -0.49, y -0.74, matching the picture) but
   the head stays down and right. Detection is right; turning "where the
   face is in the picture" into a head target goes wrong in simulation.
5. **Small things a test scene needs:** the tracker shrinks frames to 320 px
   and ignores faces under 0.3% of the picture, so the portrait must be
   about life-size at 60 cm. The floor is shiny and shows an upside-down
   reflection of the portrait; set the floor's `reflectance` to 0 next time.

Points 1-3 (and 4 once understood) could become an issue for Pollen later;
the owner decides.

## Rehearsal of the robot test list (2026-12-05, `track_scenario.json`)

Daemon 1.15.1 code, layer turn-towards-person 2026-12-05.1, portrait moved
smoothly (`sweep`; a portrait that teleports is rejected by Pollen's tracker
as a different face, so it reads as "face lost").

| Step | Result |
| --- | --- |
| B7 small move to 10° | head follows, body still |
| B6 walk to 35° | ~1 s later calm body turn to 33° (Zone A) |
| B8 fast walk to 95° | Zone B starts the body at once, body ends at 92.5°; head overshoot ~10° before settling (watch on the robot) |
| C10 "turn towards" on | smooth switch; aim kept; pitch becomes the app's (Pollen's 15° trim not applied) |
| C11 move 3° / walk back to 75° | nothing / one smooth re-aim, body follows |
| C13 face gone | holds the direction |
| D18 sleep while turned | aim and body ease to front, folds straight, offset 0 |

What the simulator cannot show: real motor behaviour, real camera timing
(#1396), the Conversation app.

## What is here

- `launcher.py`: runs the daemon in MuJoCo with harness-only adapters:
  calls `step_head_tracking()` at the same point as the robot loop, starts
  the camera rendering when headless, the camera-number correction
  (`FIX_SIM_K=1`, needed), optional turn-towards-person layer (`TTP_LAYER=1`), and a
  portrait panel that follows `panel.json` (`az_deg`, `dist`, `z`).
- `face_scene.template.xml`: the scene (empty room + portrait panel).
- `drive.py` + `smoke.json`: wakes the robot, enables tracking, records the
  head, body, face and layer status every 0.2 s; `show.py` prints them.
- The portrait is NASA's public-domain astronaut photo (the standard
  scikit-image test picture), downloaded on first run, not stored here.

```bash
DAEMON_SRC=<daemon src folder, e.g. an export of v1.15.1> \
SIM_PYTHON=<python with reachy_mini dependencies> ./run_sim.sh 1 1   # layer on, correction on
python3 drive.py track_scenario.json out.jsonl && python3 show.py out.jsonl
pkill -9 -f sim_face_tracking/launcher.py   # stop it
```

Nothing here changes the robot, the layer or Pollen's code.
