"""Run the Reachy Mini daemon in MuJoCo with a movable face panel (optionally a local daemon layer).

Test harness only (nothing here is installed anywhere):
* the simulator's control loop never calls ``step_head_tracking`` (only the
  robot backend does), so it is called right after the kinematics update, at
  the same point as in the robot loop;
* (HARNESS_STEP=0 / HARNESS_RENDER=0 switch the first two off once the
  daemon has the upstream fixes)
* the layer's hooks are pointed at MujocoBackend instead of RobotBackend;
* the face panel follows ``panel.json`` ({"az_deg": .., "dist": .., "z": ..}).
"""
import json, math, os, runpy, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
SRC, LAYER_DIR, PORT = sys.argv[1], sys.argv[2], sys.argv[3]
WITH_LAYER = os.environ.get("TTP_LAYER", "0") == "1"
sys.path.insert(0, SRC)
sys.path.insert(0, LAYER_DIR)

import numpy as np, mujoco  # noqa: E402
from reachy_mini.daemon.backend.mujoco import backend as mj  # noqa: E402

BACKEND = {}
_orig_init = mj.MujocoBackend.__init__
def _init(self, *a, **kw):
    _orig_init(self, *a, **kw)
    BACKEND["b"] = self
mj.MujocoBackend.__init__ = _init

if os.environ.get("HARNESS_STEP", "1") == "1":
    # Not needed once the daemon's MuJoCo loop steps tracking itself (#1451 fix).
    _orig_ukm = mj.MujocoBackend.update_head_kinematics_model
    def _ukm(self, *a, **kw):
        out = _orig_ukm(self, *a, **kw)
        self.step_head_tracking()
        if hasattr(self, "step_body_follow"):  # daemon code with the follow_with_body option
            self.step_body_follow()
        return out
    mj.MujocoBackend.update_head_kinematics_model = _ukm

if os.environ.get("FIX_SIM_K", "0") == "1":
    # The tracker shrinks frames and rescales K with intrinsics_for_size(), which
    # assumes K was measured at the real sensor size (_CALIBRATION_SIZE,
    # 3840x2592). Pollen's MujocoCameraSpecs.K is written for 1280x720, so its
    # centre lands near the top-left corner after rescaling. Express the true
    # sim camera (MJCF eye_camera: fovy 80 deg, square pixels) at that size.
    from reachy_mini.media import camera_constants as cc
    from reachy_mini.media import camera_utils as cu
    cal_w, cal_h = cu._CALIBRATION_SIZE
    f720 = 360.0 / math.tan(math.radians(40.0))      # focal length at 1280x720
    cc.MujocoCameraSpecs.K = np.array([
        [f720 * cal_w / 1280, 0.0, cal_w / 2],
        [0.0, f720 * cal_h / 720, cal_h / 2],
        [0.0, 0.0, 1.0]])

if os.environ.get("LAYER_STACK", "0") == "1":
    # The robot's movement layers, in the robot's order (catalog order 30, 35,
    # 40), pointed at MujocoBackend. Not loadable here: body-motor-igain (writes
    # a physical motor register), camera-model (the real lens; the simulated
    # camera is a pinhole), face-frame-sync (real camera timing, RobotBackend).
    layers = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "..", "..", "platform", "reachy_mini_daemon_layers", "layers")
    for name in ("face_loss_return", "face_tracking_tuning", "body_catch_up"):
        sys.path.insert(0, os.path.join(layers, name))
    import face_loss_return, face_tracking_tuning, body_catch_up  # noqa: E401,E402
    from reachy_mini.daemon.app.routers import sdk_ws  # noqa: E402
    from reachy_mini.daemon.backend import abstract  # noqa: E402
    face_loss_return._apply_to_class(mj.MujocoBackend)
    face_tracking_tuning._apply_to(mj.MujocoBackend, abstract, sdk_ws.router)
    body_catch_up._apply_to(mj.MujocoBackend, abstract, sdk_ws.router)
    print("LAYER_STACK applied:", face_loss_return.VERSION, face_tracking_tuning.VERSION,
          body_catch_up.VERSION, flush=True)

if WITH_LAYER:
    import turn_towards_person as ttp  # noqa: E402
    from reachy_mini.daemon.app.routers import sdk_ws  # noqa: E402
    from reachy_mini.daemon.backend import abstract  # noqa: E402
    ttp._apply_to(mj.MujocoBackend, abstract, sdk_ws.router)

def mover():
    path = os.path.join(os.environ.get("SIM_WORK_DIR", HERE), "panel.json")
    while "b" not in BACKEND:
        time.sleep(0.2)
    b = BACKEND["b"]
    if b.headless and os.environ.get("HARNESS_RENDER", "1") == "1":
        # Headless MuJoCo never renders the head camera (only the viewer path
        # starts the rendering thread); start it here, as the viewer path does.
        threading.Thread(target=b.rendering_loop, args=(mj.CAMERA_REACHY, 5005), daemon=True).start()
    bid = mujoco.mj_name2id(b.model, mujoco.mjtObj.mjOBJ_BODY, "face_panel")
    mocap = b.model.body_mocapid[bid]
    last = None
    while True:
        try:
            cfg = json.load(open(path))
        except Exception:
            cfg = {}
        key = json.dumps(cfg, sort_keys=True)
        if key != last:
            a = math.radians(cfg.get("az_deg", 0.0))
            d, z = cfg.get("dist", 0.6), cfg.get("z", 0.04)
            xa, ya = np.array([-math.sin(a), math.cos(a), 0.0]), np.array([0.0, 0.0, 1.0])
            mat = np.column_stack([xa, ya, np.cross(xa, ya)]).flatten()
            q = np.zeros(4); mujoco.mju_mat2Quat(q, mat)
            b.data.mocap_pos[mocap] = [d * math.cos(a), d * math.sin(a), z]
            b.data.mocap_quat[mocap] = q
            last = key
        time.sleep(0.05)
def snapshots():
    """SNAP_EVERY_S > 0: save what the head camera sees, with the camera's pose."""
    every = float(os.environ.get("SNAP_EVERY_S", "0"))
    if every <= 0:
        return
    out = os.path.join(os.environ.get("SIM_WORK_DIR", HERE), "frames")
    os.makedirs(out, exist_ok=True)
    while "b" not in BACKEND:
        time.sleep(0.2)
    b = BACKEND["b"]
    import cv2
    r = mujoco.Renderer(b.model, height=720, width=1280)
    cam = mujoco.mj_name2id(b.model, mujoco.mjtObj.mjOBJ_CAMERA, mj.CAMERA_REACHY)
    bid = mujoco.mj_name2id(b.model, mujoco.mjtObj.mjOBJ_BODY, "face_panel")
    t0 = time.time()
    with open(os.path.join(out, "poses.jsonl"), "w") as log:
        while True:
            r.update_scene(b.data, cam)
            im = r.render()[:, :, ::-1]
            t = round(time.time() - t0, 1)
            cv2.imwrite(os.path.join(out, f"frame_{t:06.1f}.jpg"), im)
            xmat = b.data.cam_xmat[cam].reshape(3, 3)
            fwd = -xmat[:, 2]  # MuJoCo cameras look along their -z axis
            pos = b.data.cam_xpos[cam]
            to_panel = b.data.xpos[bid] - pos
            log.write(json.dumps({
                "t": t, "cam_pos": pos.round(3).tolist(), "cam_forward": fwd.round(3).tolist(),
                "cam_up": xmat[:, 1].round(3).tolist(),
                "panel_pos": b.data.xpos[bid].round(3).tolist(),
                "cam_yaw_deg": round(math.degrees(math.atan2(fwd[1], fwd[0])), 1),
                "cam_pitch_down_deg": round(-math.degrees(math.asin(max(-1, min(1, fwd[2])))), 1),
                "panel_dir_yaw_deg": round(math.degrees(math.atan2(to_panel[1], to_panel[0])), 1),
            }) + "\n")
            log.flush()
            time.sleep(every)

threading.Thread(target=mover, daemon=True).start()
threading.Thread(target=snapshots, daemon=True).start()

mjcf = os.path.join(SRC, "reachy_mini/descriptions/reachy_mini/mjcf")
work = os.environ.get("SIM_WORK_DIR", HERE)
template = open(os.path.join(HERE, "face_scene.template.xml")).read()
with open(os.path.join(work, "face_scene.xml"), "w") as f:
    f.write(template.replace("{MJCF}", mjcf).replace("{HERE}", work))
scene = os.path.relpath(os.path.join(work, "face_scene"), os.path.join(mjcf, "scenes"))
sys.argv = ["reachy-mini-daemon", "--sim", "--headless", "--scene", scene,
            "--fastapi-port", PORT, "--no-preload-datasets", "--no-nfc",
            "--no-wake-up-on-start", "--log-level", "INFO"]
runpy.run_module("reachy_mini.daemon.app.main", run_name="__main__")
