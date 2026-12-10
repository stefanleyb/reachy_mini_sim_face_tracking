# Reachy Mini face tracking in the MuJoCo simulator

Test Reachy Mini's face tracking on your computer, without a robot.
A simulated robot looks at a life-size portrait.
You move the portrait around the robot.
The robot's built-in face tracking follows it, as on the real robot.

## Contents

- [What it does](#what-it-does)
- [What it cannot show](#what-it-cannot-show)
- [What you need](#what-you-need)
- [Start the simulator](#start-the-simulator)
- [Normal mode and test mode](#normal-mode-and-test-mode)
- [Sounds in test mode](#sounds-in-test-mode)
- [Run a scenario](#run-a-scenario)
- [Write a scenario](#write-a-scenario)
- [Other options](#other-options)
- [Options for our own layers](#options-for-our-own-layers)
- [The simulator gaps it works around](#the-simulator-gaps-it-works-around)
- [What we found with it](#what-we-found-with-it)
- [Files](#files)
- [Licence](#licence)

## What it does

Reachy Mini's daemon has face tracking built in.
The head follows a face seen by the camera.
In Pollen Robotics' MuJoCo simulator, this does not work out of the box.
Nothing moves.

This tool fills the gaps.
It does not change Pollen's code.
With it, you can:

- try changes to face tracking before putting them on a robot;
- replay the same face movements again and again;
- record what the head, the body and the tracker do, every 0.2 s.

## What it cannot show

A simulator is not the robot.
It cannot show:

- how the real motors behave;
- the real camera's lens (the simulated camera is a perfect pinhole);
- the real camera's timing;
- apps such as the Conversation app.

## What you need

1. **The Reachy Mini daemon's source.**
   For example, an export of a release:
   `git -C reachy_mini archive v1.16.0 src | tar -x -C /tmp/rm-1.16.0`
2. **A Python environment with the daemon's dependencies, including MuJoCo.**
   For example, the one `uv sync` creates in a `reachy_mini` checkout.

## Start the simulator

1. Tell the tool where the daemon's source is:
   `export DAEMON_SRC=/tmp/rm-1.16.0/src`
2. Tell it which Python to use:
   `export SIM_PYTHON=/path/to/reachy_mini/.venv/bin/python`
3. Start the simulated robot:
   `./run_sim.sh`
4. Wait for `daemon: running`.
   The daemon now answers on `http://127.0.0.1:8123`.
5. When you are done, stop it:
   `pkill -9 -f sim_face_tracking/launcher.py`

The first start downloads the portrait.
It is NASA's public-domain astronaut photo, the standard scikit-image test picture.
It is not stored here.

## Normal mode and test mode

There are two modes.

| | Normal mode (default) | Test mode (`SIM_HEADLESS=1`) |
|---|---|---|
| Start | `./run_sim.sh` | `SIM_HEADLESS=1 ./run_sim.sh` |
| 3D window | yes | no |
| Sound on the computer's speakers | yes | no: saved to files instead |
| Computer's microphone | used | never opened |
| Made for | trying things by hand | automated tests |

Normal mode behaves like Pollen's simulator.
On macOS, its window opens through MuJoCo's `mjpython`.
`mjpython` sits next to `SIM_PYTHON`.

An automated test should not rely on live audio.
It should prepare its recorded audio in advance.
That makes it reproducible.

## Sounds in test mode

In test mode, the robot still makes its sounds.
They just do not reach the speakers.
Each one is saved as a WAV file instead.

- Pollen's sound path runs unchanged.
  The head still wobbles while a sound plays.
  Each sound still ends on time.
- Only the last step changes: the speaker becomes a recorder.
- Files go to `sounds/`, numbered in order (`001-wake_up.wav`).
- `sounds.jsonl` lists each sound with its time.
- Sound files are recorded: the wake-up sound, the emotions' sound clips.
- Live audio an app streams to the robot is recorded too, as `live-audio`.

## Run a scenario

A scenario moves the portrait and calls the robot.
It records what happens.

1. Start the simulator (see above).
2. Run a scenario:
   `python3 drive.py track_scenario.json out.jsonl`
3. Print what happened:
   `python3 show.py out.jsonl`

Ready-made scenarios:

- `smoke.json` wakes the robot.
  It starts tracking with the face straight ahead.
- `track_scenario.json` walks the portrait to several positions.

## Write a scenario

A scenario is a JSON list of steps.
There are four kinds of step.

| Step | What it does | Example |
|---|---|---|
| `panel` | Puts the portrait somewhere | `["panel", {"az_deg": 30}]` |
| `sweep` | Moves it smoothly, like a person walking | `["sweep", 0, 35, 2.0, "walks to 35"]` |
| `call` | Calls the daemon's API | `["call", "POST", "/api/move/play/wake_up"]` |
| `watch` | Records for a while, with a label | `["watch", 4, "waking"]` |

`az_deg` is the angle around the robot.
`panel` also takes `dist` (distance) and `z` (height).

Move the portrait smoothly.
The tracker treats a portrait that jumps as a different face.

## Other options

Each option is an environment variable.
Put it before `./run_sim.sh` or `python3 drive.py`.

| Option | Effect |
|---|---|
| `SIM_HEADLESS=1` | Test mode (see above). |
| `SNAP_EVERY_S=1` | Saves what the head camera sees, every second, in `frames/`. |
| `SAMPLE_S=0.05` | `drive.py` records every 0.05 s instead of every 0.2 s. |
| `STATUS_ROUTE=/api/...` | `drive.py` also records this daemon status page. |
| `PICKER_RESET_ON_PAUSE=1` | Daemon 1.16.0 behaves like Pollen's main when tracking pauses. The face picker forgets where the face was. The first face seen after resuming is taken. |
| `HARNESS_STEP=0`, `HARNESS_RENDER=0`, `FIX_SIM_K=0` | Turn off one workaround each (see below). |

`./run_sim.sh` also takes two optional numbers.
Leave the first one at 0.
A second number of 0 turns off the camera workaround: `./run_sim.sh 0 0`.

## Options for our own layers

These options load our own daemon layers.
The layers change how the robot moves.
They are not published yet.
Without them, these options do not work.

### Movement layers: `LAYER_STACK=1`

- Loads face-loss-return, face-tracking-tuning and body-catch-up.
- Our other layers need real hardware.
- `face_loss_hand_back_scenario.json` checks what happens when a face is lost while an app holds the head to one side.
- Record it with `STATUS_ROUTE=/api/layers/body-catch-up/status`.
- A layer that refuses the daemon version is skipped, with a message.

### Head envelope: `HEAD_ENVELOPE=1`

- Keeps every head position within what the robot can reach.
- Works with or without the other layers.
- Status: `/api/layers/head-envelope/status`.
- To see it work, play an emotion:
  `curl -X POST localhost:8123/api/move/play/recorded-move-dataset/pollen-robotics/reachy-mini-emotions-library/cheerful1`
- Then count `IK error` lines in `sim.log`.
  There are 17 without the layer.
  There are none with it.

### Aim frames: `LAYER_STACK=1 AIM_FRAMES=1`

- Lets an app's movements follow the face's direction.
- Status: `/api/layers/aim-frames/status`.
- `aim_frames_scenario.json` switches between frames.
  Meanwhile an app nods, tracking pauses, and the face is lost.
- `aim_frames_moves_scenario.json` checks moves.
  An absolute move is played exactly.
  A face lost during a move is held until the move ends.
- `python3 stream_fields.py out.jsonl` checks per-command settings.
  It talks to the daemon like Pollen's Python toolkit.
  It streams a nod marked `"frame": "towards"` and `"in_control": true`.
  Then it streams the same nod unmarked.

### Face frame sync: `FRAME_SYNC=1`

Works with daemon 1.16.0 or 1.15.1.
It places each face using where the head was when the picture was taken.

- It is the robot's own file, unchanged.
- The launcher checks its fingerprint and refuses a different file.
- It is applied last, as on the robot.

Three things differ from the robot.
All three are in the launcher.

1. **Version check skipped.**
   The layer checks that the daemon is the installed version.
   Here the daemon runs from a source folder, so that check is skipped.
   Its checks of the daemon code's shape still run.
2. **Camera delay.**
   The robot's camera delay is 12 ms.
   The simulator's is 44 ms: 30 ms to draw the picture, 14 ms to carry it.
   We measured it with `FRAME_SYNC_MEASURE=1`.
   Override it with `SIM_CAPTURE_LAG_S`.
3. **No repeated pictures.**
   The simulator draws 25 pictures a second.
   Pollen's simulated camera repeats each one to reach 60.
   Each repeat gets a later time stamp.
   A real camera never does that, so the launcher removes the repeats.

The lens correction stays out.
The simulated camera has no lens distortion.

On Pollen's main, face frame sync is not needed.
Pollen merged the same fix (#1396).
The layer refuses to load there.

## The simulator gaps it works around

We found three gaps, with daemon 1.15.1.

1. **The simulator never runs face tracking.**
   Only the robot's control loop calls the tracking step.
   The tool calls it at the same point.
   Pollen fix proposed: [#1622](https://github.com/pollen-robotics/reachy_mini/pull/1622).
2. **Without the 3D window, the head camera produces no pictures.**
   Camera rendering only starts with the window.
   The tool starts it in test mode.
   Pollen fix proposed: [#1623](https://github.com/pollen-robotics/reachy_mini/pull/1623).
3. **The simulated camera's numbers do not match its picture.**
   The tracker treats them as if they came from the real sensor.
   The picture's centre then lands near its top-left corner.
   The head runs away.
   The tool restates the camera's numbers in the sensor's terms.
   Pollen fixed this in [#1610](https://github.com/pollen-robotics/reachy_mini/pull/1610).
   The fix is merged but not yet in a release.
   On code that has it, run `./run_sim.sh 0 0`.

Each workaround can be turned off (see [Other options](#other-options)).
That shows whether your daemon still needs it.

## What we found with it

- With the three workarounds, Pollen's face tracking works as designed.
- The face ends centred left-right.
  It sits about 15° above the picture's centre.
  That is the daemon's deliberate downward aim in 1.15.1.
- The portrait must be about life-size at 60 cm.
  The tracker works on 320-pixel-wide pictures.
  It ignores faces smaller than 0.3 % of the picture.
- The scene's floor is shiny.
  It reflects the portrait upside down.
  Setting its `reflectance` to 0 avoids that.

## Files

| File | What it is |
|---|---|
| `run_sim.sh` | Starts the simulator and waits until it is ready. |
| `launcher.py` | Runs the daemon in MuJoCo with the workarounds and the portrait. |
| `wait_ready.py` | Waits until the daemon answers. |
| `face_scene.template.xml` | The scene: an empty room and the portrait. |
| `drive.py` | Runs a scenario and records it. |
| `show.py` | Prints a recording. |
| `stream_fields.py` | Streams head commands like Pollen's Python toolkit, with per-command settings. |
| `*.json` | Ready-made scenarios. |

Nothing here changes a robot or Pollen's code.

## Licence

Apache 2.0, like Pollen Robotics' Reachy Mini code.
