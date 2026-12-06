# Drafts for Pollen (owner reviews each text before it is posted)

Posted: comment on #1610 (2026-12-05, approved by the owner):
https://github.com/pollen-robotics/reachy_mini/pull/1610#issuecomment-7444409656

Published 2026-12-05 after the owner's approval (texts as approved):
- PR #1622 "Simulator: make face tracking actually move the head"
  (branch fix/sim-head-tracking, 91a0e5553f) — fixes #1451 (simulator part)
- PR #1623 "Simulator: the robot is blind without the 3D window"
  (branch fix/sim-headless-camera, 5148b6769d)
Checked before publishing: neither gap was deliberate. Tracking was added
only to the robot loop in #1177 and never existed in the sim loop; the
camera thread was inside the viewer block from the start (Aug 2025, when
there was no headless mode) and was switched off as a side effect when
`--headless` was added (083b0b913f, Sept 2025).

Owner's writing rules (2026-12-05): human-friendly first; start with what a
person experiences and why it matters, then the likely cause, then our fix
and why it is built this way; no pile of cross-links; we share fixes that
work for us, we don't ask for or offer extra design work.

Headless camera: now a fix too, branch `fix/sim-headless-camera` (5148b6769d,
+ test, fails without / passes with; Pollen's 16 headless daemon/app tests
pass). All three together (`test/all-sim-fixes`) track the portrait with no
harness workaround (HARNESS_STEP=0 HARNESS_RENDER=0).

Older drafts below are superseded by the versions shown to the owner.

State on 2026-12-05 (Pollen `main` 77e6fbcb2c):

- #1450 (sim camera numbers wrong) — opened 2026-10-05 by another user;
  Pollen says it is fixed in PR #1610 (open, review required). PR #1468
  (community, same fix) is open and superseded by #1610.
- #1451 (MuJoCo / mockup-sim loops never call `step_head_tracking()`) — open,
  no fix proposed. Our fix: local branch `fix/sim-head-tracking` in
  `upstream/reachy_mini_sim_fix` (commit 083e7cd6e8), 4 lines + 1 test
  (fails without the fix, passes with it).
- Headless MuJoCo renders no head camera — no issue found.

Verified together (local branch `test/sim-fix-with-1610` = our fix + #1610)
in MuJoCo with a moving life-size portrait (`tools/sim_face_tracking`,
`pollen_check.json`, launcher workarounds off except the headless camera):
face held centred left-right (|x| ≤ 0.03 settled) from 20° left to 20°
right; vertical offset constant at y ≈ -0.32 = the deliberate 15° pitch trim.

---

## 1. Pull request: fix(sim): step head tracking in the MuJoCo loop

Fixes #1451 (MuJoCo part).

The robot loop calls `step_head_tracking()` right after
`update_head_kinematics_model(...)` and before IK. The MuJoCo loop never
called it, so `start_head_tracking()` started the detector in `--sim` but the
head never moved. This calls it at the same point.

Mockup-sim is unchanged on purpose: its camera is the fixed host webcam, so
stepping tracking there would need a fixed-camera aim (the positive-feedback
runaway described in #1451). Happy to follow up on that separately.

**Testing**
- New `tests/unit_tests/test_mujoco_head_tracking.py`: runs the headless
  MuJoCo loop and checks tracking is stepped before IK (fails on `main`,
  passes with this change). `ruff check` / `ruff format` clean.
- End to end, together with #1610, in MuJoCo with a portrait moved from 20°
  left to 20° right in front of the robot: the head keeps the face centred
  left-right; the face sits ~15° above the picture centre, which is
  `_TRACKING_PITCH_TRIM_RAD`. Without #1610 the head settles ~45° off the
  face, as described in #1450.
- Not tested on hardware (simulation-only change).

**AI assistance:** an agent wrote this change; I ran the tests and the
simulation check. (owner to adjust)

## 2. Comment on #1610 (evidence it works in simulation)

Tested this branch in MuJoCo together with a fix for #1451 (head tracking is
not stepped in the sim loop, so without it #1610 cannot show its effect in
`--sim`): a life-size portrait walked from 20° left to 20° right in front of
the robot. The head keeps the face centred left-right (|x| ≤ 0.03 of the
half-width once settled), and the face sits at a constant ~15° above the
picture centre (the tracking pitch trim). On `main` the same set-up settles
~45° off the face. Set-up and recordings available if useful.

## 3. New issue: headless MuJoCo never renders the head camera

`--sim --headless` gives no camera frames: `MujocoBackend.run()` starts
`rendering_loop` only inside `if not self.headless:` (the viewer branch).
So anything camera-based (head tracking, apps reading the camera) is blind in
headless simulation, the natural mode for automated tests and for macOS
without `mjpython`.

Starting the same `rendering_loop` thread when headless works on macOS
(offscreen `mujoco.Renderer`, verified with face tracking end to end). It
should only start when media is enabled: today the backend does not know
that, and the unit tests run `sim=True, headless=True, no_media=True`, where
rendering would be wasted and may need a GL context in CI. Suggested: pass
`render_camera = not no_media` from the daemon to `MujocoBackend`, start the
rendering thread when `render_camera` (viewer or not), and log a warning if
the offscreen renderer cannot be created instead of failing silently.

## 2026-12-06: AI disclosure corrected
Both PRs: AI assistance now says "An agent produced this PR, and I have not run it myself", plus who did what; commits re-signed with `Assisted-by: Claude:claude-opus-5-5` (code unchanged): #1622 ddac5c52cb, #1623 6c3c3527a1.
