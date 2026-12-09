# Reachy Mini face tracking in the MuJoCo simulator

Test Reachy Mini's face tracking on your computer, without a robot: a
simulated robot looks at a life-size portrait that you can move around it,
and its built-in face tracking follows it, as on the real robot.

## Why you might want this

Reachy Mini's daemon has face tracking built in (the head follows a face seen
by its camera). In Pollen Robotics' MuJoCo simulator it does not work out of
the box: nothing moves. This harness fills the gaps without changing Pollen's
code, so you can:

- try changes to face tracking before putting them on a robot;
- replay the same face movements again and again;
- record what the head, the body and the tracker do, every 0.2 s.

What a simulator cannot show: how the real motors behave, the real camera's
lens (its distortion and calibration: the simulated camera is a perfect
pinhole), the real camera's timing, or apps such as the Conversation app.

## What it works around

Three gaps of the simulator (found with daemon 1.15.1):

1. **The simulator never runs face tracking.** Only the robot's control loop
   calls the tracking step; the simulator's loop does not. The harness calls
   it at the same point as the robot loop.
2. **Without the 3D window, the head camera produces no pictures.** Camera
   rendering only starts with the viewer. The harness starts it when the
   simulator runs headless.
3. **The simulated camera's numbers do not match its picture.** The tracker
   rescales the camera numbers as if they were measured on the real sensor,
   which puts the picture's centre near its top-left corner, so the head runs
   away. The harness expresses the simulated camera in the sensor's terms
   (`FIX_SIM_K=1`, the default).

Fixes for 1 and 2 are proposed to Pollen in
[#1622](https://github.com/pollen-robotics/reachy_mini/pull/1622) and
[#1623](https://github.com/pollen-robotics/reachy_mini/pull/1623). Pollen fixed
3 in [#1610](https://github.com/pollen-robotics/reachy_mini/pull/1610)
(merged December 2026, not yet in a release); on code that contains it, the
correction should no longer be needed (`./run_sim.sh 0 0`; not re-tested
here yet). Each workaround can be switched
off (`HARNESS_STEP=0`, `HARNESS_RENDER=0`, `FIX_SIM_K=0`) to check whether the
daemon you run still needs it.

## How to use it

You need:

- the Reachy Mini daemon's source, for example an export of a release:
  `git -C reachy_mini archive v1.15.1 src | tar -x -C /tmp/rm-1.15.1`;
- a Python environment with the daemon's dependencies, including MuJoCo
  (for example the one `uv sync` creates in a `reachy_mini` checkout).

```bash
DAEMON_SRC=/tmp/rm-1.15.1/src \
SIM_PYTHON=/path/to/reachy_mini/.venv/bin/python \
./run_sim.sh                                   # starts the simulated robot (headless)

python3 drive.py track_scenario.json out.jsonl # runs a scenario and records it
python3 show.py out.jsonl                      # prints what happened

pkill -9 -f sim_face_tracking/launcher.py      # stops the simulator
```

The first run downloads the portrait: NASA's public-domain astronaut photo
(the standard scikit-image test picture). It is not stored here.

### Scenarios

A scenario is a JSON list of steps: move the portrait (`panel`, with `az_deg`
around the robot, optional `dist` and `z`), move it smoothly (`sweep`), call
the daemon's API (`call`), and record for a while (`watch`). `smoke.json`
wakes the robot and starts tracking with the face straight ahead;
`track_scenario.json` walks the portrait to several positions. Move the
portrait smoothly: one that jumps is treated by the tracker as a different
face.

`LAYER_STACK=1 ./run_sim.sh` also loads the movement layers of
[reachy_mini_daemon_layers](../../platform/reachy_mini_daemon_layers)
(face-loss-return, face-tracking-tuning, body-catch-up) onto the simulated
robot; the others need real hardware. `face_loss_hand_back_scenario.json`
checks what happens when a face is lost while an app holds the head to one
side (record it with `STATUS_ROUTE=/api/layers/body-catch-up/status`).

`SNAP_EVERY_S=1` also saves what the head camera sees, with the head pose,
every second, in `frames/`.

## What we found with it

- With the three workarounds, Pollen's face tracking behaves as designed: the
  face ends centred left-right and about 15° above the centre of the picture,
  which is the daemon's deliberate downward aim in 1.15.1.
- The portrait must be about life-size at 60 cm: the tracker works on
  320-pixel-wide pictures and ignores faces under 0.3 % of the picture.
- The scene's floor is shiny and reflects the portrait upside down; setting
  its `reflectance` to 0 avoids it.

## Files

- `launcher.py`: runs the daemon in MuJoCo with the workarounds and the
  portrait panel, which follows `panel.json`.
- `run_sim.sh`: starts it in the background and waits until it is ready.
- `face_scene.template.xml`: the scene (an empty room and the portrait panel).
- `drive.py`, `show.py`: run a scenario and print the recording.

Nothing here changes a robot or Pollen's code.

## Licence

Apache 2.0, like Pollen Robotics' Reachy Mini code.
