# Face tracking in the MuJoCo simulator (2026-12-05)

Question from the owner: can we test face tracking and "turn towards the
person" in Pollen's simulator before using the robot?

**Answer, for now: no. Pollen's own face tracking does not work in the
simulator, even without our layer.** We stopped there on purpose (owner:
don't spend long fixing the simulator). The set-up is kept so the work can be
picked up again.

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
4. **With 1-3 worked around, stock tracking still runs away.** With the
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

## What is here

- `launcher.py`: runs the daemon in MuJoCo with harness-only adapters:
  calls `step_head_tracking()` at the same point as the robot loop, starts
  the camera rendering when headless, optional corrected camera numbers
  (`FIX_SIM_K=1`), optional turn-towards-person layer (`TTP_LAYER=1`), and a
  portrait panel that follows `panel.json` (`az_deg`, `dist`, `z`).
- `face_scene.template.xml`: the scene (empty room + portrait panel).
- `drive.py` + `smoke.json`: wakes the robot, enables tracking, records the
  head, body, face and layer status every 0.2 s; `show.py` prints them.
- The portrait is NASA's public-domain astronaut photo (the standard
  scikit-image test picture), downloaded on first run, not stored here.

```bash
DAEMON_SRC=<daemon src folder, e.g. an export of v1.15.1> \
SIM_PYTHON=<python with reachy_mini dependencies> ./run_sim.sh 0 0
python3 drive.py smoke.json out.jsonl && python3 show.py out.jsonl
pkill -9 -f sim_face_tracking/launcher.py   # stop it
```

Nothing here changes the robot, the layer or Pollen's code.
