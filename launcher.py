"""Run daemon 1.15.1 in MuJoCo with the turn-towards-person layer and a movable face panel.

Test harness only (nothing here is installed anywhere):
* the simulator's control loop never calls ``step_head_tracking`` (only the
  robot backend does), so it is called right after the kinematics update, at
  the same point as in the robot loop;
* the layer's hooks are pointed at MujocoBackend instead of RobotBackend;
* the face panel follows ``panel.json`` ({"az_deg": .., "dist": .., "z": ..}).
"""
import json, math, os, runpy, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
SRC, LAYER_DIR, PORT = sys.argv[1], sys.argv[2], sys.argv[3]
WITH_LAYER = os.environ.get("TTP_LAYER", "1") == "1"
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

_orig_ukm = mj.MujocoBackend.update_head_kinematics_model
def _ukm(self, *a, **kw):
    out = _orig_ukm(self, *a, **kw)
    self.step_head_tracking()
    return out
mj.MujocoBackend.update_head_kinematics_model = _ukm

if os.environ.get("FIX_SIM_K", "0") == "1":
    # MJCF eye_camera: fovy 80 deg at 1280x720 -> f = 360 / tan(40 deg), square pixels.
    from reachy_mini.media import camera_constants as cc
    f = 360.0 / math.tan(math.radians(40.0))
    cc.MujocoCameraSpecs.K = np.array([[f, 0.0, 640.0], [0.0, f, 360.0], [0.0, 0.0, 1.0]])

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
    if b.headless:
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
threading.Thread(target=mover, daemon=True).start()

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
