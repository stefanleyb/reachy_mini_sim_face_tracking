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
    # camera is a pinhole). face-frame-sync is loaded separately (FRAME_SYNC=1).
    layers = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "..", "..", "platform", "reachy_mini_daemon_layers", "layers")
    for name in ("face_loss_return", "face_tracking_tuning", "body_catch_up"):
        sys.path.insert(0, os.path.join(layers, name))
    import face_loss_return, face_tracking_tuning, body_catch_up  # noqa: E401,E402
    from reachy_mini.daemon.app.routers import sdk_ws  # noqa: E402
    from reachy_mini.daemon.backend import abstract  # noqa: E402
    # A layer that refuses this daemon version is skipped and said so (e.g.
    # face-tracking-tuning on Pollen's main: the pitch trim it tunes is gone).
    for _layer, _apply in (
        (face_loss_return, lambda: face_loss_return._apply_to_class(mj.MujocoBackend)),
        (face_tracking_tuning, lambda: face_tracking_tuning._apply_to(mj.MujocoBackend, abstract, sdk_ws.router)),
        (body_catch_up, lambda: body_catch_up._apply_to(mj.MujocoBackend, abstract, sdk_ws.router)),
    ):
        try:
            _apply()
        except RuntimeError as exc:
            print("LAYER_STACK skipped", _layer.__name__, "-", exc, flush=True)
    print("LAYER_STACK applied:", ", ".join(
        f"{m.__name__} {m.VERSION}" for m in (face_loss_return, face_tracking_tuning, body_catch_up)
        if m.is_applied()), flush=True)
    if os.environ.get("AIM_FRAMES", "0") == "1":
        # aim-frames (step 1), applied last as on the robot (catalog order 45).
        sys.path.insert(0, os.path.join(layers, "aim_frames"))
        import aim_frames  # noqa: E402
        from reachy_mini.utils import interpolation  # noqa: E402
        aim_frames._apply_to(mj.MujocoBackend, abstract, interpolation, sdk_ws.router)
        print("AIM_FRAMES applied:", aim_frames.VERSION, flush=True)

HEADLESS = os.environ.get("SIM_HEADLESS", "0") == "1"
if HEADLESS:
    # Headless test mode, SIM_HEADLESS=1 (owner, 2026-12-10): one mode for
    # automated runs that opens no window, plays nothing on the computer's
    # speakers and never opens its microphone. The default (owner's choice) is
    # Pollen's normal simulator: 3D window, sound and microphone.
    # * Speakers: Pollen's sound path runs unchanged (the head's speech wobble,
    #   the end of each sound); only its last element, the speaker, is replaced
    #   by a recorder. Every sound the robot would play is saved as a WAV file in
    #   sounds/, listed in sounds.jsonl: sound files (wake-up, emotions' clips)
    #   and live audio an app streams to the robot (its voice).
    # * Microphone: the media server skips sound capture when its audio source is
    #   None (Pollen's own path for a robot without its sound card); the camera
    #   keeps running. A test that needs the robot to hear something prepares its
    #   recorded audio in advance, for reproducibility (owner).
    import wave  # noqa: E402

    import numpy as _np  # noqa: E402
    from gi.repository import Gst as _Gst  # noqa: E402
    from reachy_mini.media import media_server as _silent_media  # noqa: E402

    SOUND_DIR = os.path.join(os.environ.get("SIM_WORK_DIR", HERE), "sounds")
    SOUND_INDEX = os.path.join(os.environ.get("SIM_WORK_DIR", HERE), "sounds.jsonl")
    os.makedirs(SOUND_DIR, exist_ok=True)
    open(SOUND_INDEX, "w").close()
    _sound_name = threading.local()
    _sound_lock = threading.Lock()
    _sound_count = [0]

    def _note_sound(entry):
        entry["t"] = round(time.time(), 3)
        with _sound_lock, open(SOUND_INDEX, "a") as f:
            f.write(json.dumps(entry) + "\n")

    def _recording_sink(name):
        """A sink that plays at the speaker's pace and writes what it gets to a WAV file."""
        sink = _Gst.ElementFactory.make("fakesink")
        sink.set_property("sync", True)
        state = {"wav": None}

        def on_buffer(pad, info):
            buf = info.get_buffer()
            if state["wav"] is None:
                caps = pad.get_current_caps().get_structure(0)
                rate, channels = caps.get_value("rate"), caps.get_value("channels")
                fmt = caps.get_value("format")
                with _sound_lock:
                    _sound_count[0] += 1
                    number = _sound_count[0]
                path = os.path.join(SOUND_DIR, f"{number:03d}-{name}.wav")
                w = wave.open(path, "wb")
                w.setnchannels(channels)
                w.setsampwidth(2)
                w.setframerate(rate)
                state["wav"], state["fmt"] = w, fmt
                _note_sound({"event": "audio out", "sound": name, "wav": os.path.relpath(path, HERE),
                             "rate": rate, "channels": channels, "format": fmt})
            ok, data = buf.map(_Gst.MapFlags.READ)
            if ok:
                try:
                    raw = bytes(data.data)
                finally:
                    buf.unmap(data)
                fmt = state["fmt"]
                if fmt == "S16LE":
                    pcm = raw
                elif fmt == "F32LE":
                    pcm = (_np.clip(_np.frombuffer(raw, "<f4"), -1, 1) * 32767).astype("<i2").tobytes()
                elif fmt == "S32LE":
                    pcm = (_np.frombuffer(raw, "<i4") >> 16).astype("<i2").tobytes()
                else:
                    pcm = b""
                state["wav"].writeframes(pcm)  # keeps the WAV header up to date
            return _Gst.PadProbeReturn.OK

        sink.get_static_pad("sink").add_probe(_Gst.PadProbeType.BUFFER, on_buffer)
        return sink

    _stock_play_sound = _silent_media.GstMediaServer.play_sound

    def _play_sound(self, sound_file):
        name = os.path.splitext(os.path.basename(str(sound_file)))[0]
        _sound_name.value = name
        try:
            played = _stock_play_sound(self, sound_file)
        finally:
            _sound_name.value = None
        _note_sound({"event": "play_sound", "sound": name, "file": os.path.basename(str(sound_file)), "played": played})
        return played

    _silent_media.GstMediaServer.play_sound = _play_sound
    _silent_media.GstMediaServer._build_audiosink_element = (
        lambda self: _recording_sink(getattr(_sound_name, "value", None) or "live-audio"))
    _silent_media.GstMediaServer._build_audio_source = lambda self: None
    print("SIM_HEADLESS: no window, sounds recorded to sounds/ instead of played, "
          "microphone not opened", flush=True)
else:
    print("SIM_HEADLESS=0: 3D window, Pollen's sound and microphone", flush=True)

if os.environ.get("HEAD_ENVELOPE", "0") == "1":
    # head-envelope: the layer's own apply(), unchanged. It wraps the analytical
    # kinematics, which the simulator uses exactly as the robot does, so nothing
    # needs pointing at MujocoBackend. Independent of LAYER_STACK.
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                                    "platform", "reachy_mini_daemon_layers", "layers", "head_envelope"))
    import head_envelope  # noqa: E402
    head_envelope.apply()
    print("HEAD_ENVELOPE applied:", head_envelope.VERSION, flush=True)

FRAME_SENT_T = {}
FRAME_RENDER_T = {}  # FRAME_SYNC_MEASURE: picture number -> monotonic time the scene was copied
FRAME_STAMP_BITS, FRAME_STAMP_BLOCK = 12, 64  # 12 black/white 64x48 blocks, top-left


def _measure_lag_log(line):
    path = os.path.join(os.environ.get("SIM_WORK_DIR", HERE), "frame_lag.jsonl")
    with open(path, "a") as f:
        f.write(json.dumps(line) + "\n")


if os.environ.get("FRAME_SYNC", "0") == "1":
    # face-frame-sync: the robot's own file, unchanged (fingerprint checked
    # against the catalog), applied last as on the robot (catalog order 90).
    # Only two things differ, both here:
    # * its "installed copy of daemon 1.15.1/1.16.0" check is replaced by the
    #   same stock-code shape checks without it (the simulator runs the daemon
    #   from a source folder);
    # * the robot's 12 ms camera lag is replaced by the simulator's own
    #   (SIM_CAPTURE_LAG_S; measure it with FRAME_SYNC_MEASURE=1).
    # Its backend half is installed on MujocoBackend instead of RobotBackend.
    import hashlib, inspect  # noqa: E401,E402
    layers = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "..", "..", "platform", "reachy_mini_daemon_layers")
    ffs_file = os.path.join(layers, "layers", "face_frame_sync", "face_frame_sync.py")
    catalog = json.load(open(os.path.join(layers, "layers.json")))
    expected = next(l for l in catalog["layers"] if l["name"] == "face-frame-sync")
    digest = hashlib.sha256(open(ffs_file, "rb").read()).hexdigest()
    if digest != expected["sha256"]["face_frame_sync.py"]:
        raise SystemExit("face_frame_sync.py differs from the catalog's: not the robot's file")
    sys.path.insert(0, os.path.dirname(ffs_file))
    import face_frame_sync as ffs  # noqa: E402

    def _check_shape_only(abstract, face_tracking, media_server):
        sources = {
            "set_tracking_face": abstract.Backend.set_tracking_face,
            "step_head_tracking": abstract.Backend.step_head_tracking,
            "enable_head_tracking": abstract.Backend.enable_head_tracking,
            "_run": face_tracking.FaceTracker._run,
            "_process_detections_call": face_tracking.FaceTracker._run,
            "_build_ipc_branch": media_server.GstMediaServer._build_ipc_branch,
        }
        for key, function in sources.items():
            if ffs._REQUIRED_SOURCE[key] not in inspect.getsource(function):
                raise RuntimeError(f"stock {key} changed shape; face-frame-sync must be reviewed")
    ffs._check_compatible = _check_shape_only
    ffs.CAPTURE_TIME_LAG_S = float(os.environ.get("SIM_CAPTURE_LAG_S", "0.044"))  # measured 2026-12-09
    from reachy_mini.daemon.backend.robot import backend as robot_backend  # noqa: E402
    _real_robot_backend = robot_backend.RobotBackend
    robot_backend.RobotBackend = mj.MujocoBackend  # apply() patches "RobotBackend"
    try:
        ffs.apply()
    finally:
        robot_backend.RobotBackend = _real_robot_backend
    # A real camera never repeats a picture. The simulator renders 25 pictures
    # a second and Pollen's sim source re-times them to the camera's 60 with
    # videorate, which repeats each one 2-3 times, each repeat stamped later
    # than the picture really is (up to 40 ms). Let videorate drop, never repeat.
    from reachy_mini.media import media_server as _ms  # noqa: E402
    _orig_sim_source = _ms.GstMediaServer._build_sim_source
    def _sim_source_no_repeats(self, *a, **kw):
        elements = _orig_sim_source(self, *a, **kw)
        for element in elements:
            factory = element.get_factory()
            if factory is not None and factory.get_name() == "videorate":
                element.set_property("drop-only", True)
        return elements
    _ms.GstMediaServer._build_sim_source = _sim_source_no_repeats
    print("FRAME_SYNC applied:", ffs.VERSION, "(robot file", digest[:12] + ")",
          "lag", ffs.CAPTURE_TIME_LAG_S, "s", flush=True)

    if os.environ.get("FRAME_SYNC_MEASURE", "0") == "1":
        # Each rendered picture carries its number in black/white blocks; the
        # face tracker's side reads it back and logs the capture time the layer
        # computed minus the moment the scene was copied for that picture.
        import gi  # noqa: E402
        gi.require_version("Gst", "1.0"); gi.require_version("GstApp", "1.0")
        from gi.repository import Gst, GstApp  # noqa: E402
        _recorded = {}
        _orig_record = ffs.CameraFrameTimestamps.record
        def _record(self, frame_offset, *a, **kw):
            ts = _orig_record(self, frame_offset, *a, **kw)
            _recorded[int(frame_offset)] = ts
            if len(_recorded) > 512:
                _recorded.pop(next(iter(_recorded)))
            return ts
        ffs.CameraFrameTimestamps.record = _record
        _orig_pull = GstApp.AppSink.try_pull_sample
        def _pull(self, *a, **kw):
            sample = _orig_pull(self, *a, **kw)
            if sample is None:
                return sample
            buf, caps = sample.get_buffer(), sample.get_caps().get_structure(0)
            w, h = caps.get_value("width"), caps.get_value("height")
            ok, info = buf.map(Gst.MapFlags.READ)
            if ok:
                try:
                    img = np.frombuffer(info.data, np.uint8)[: w * h * 3].reshape(h, w, 3)
                    s = w / 1280.0
                    row = int(24 * s)
                    bits = [img[row, int((i + 0.5) * FRAME_STAMP_BLOCK * s)].mean() > 128
                            for i in range(FRAME_STAMP_BITS)]
                    n = sum(1 << i for i, b in enumerate(bits) if b)
                finally:
                    buf.unmap(info)
                t_render = FRAME_RENDER_T.get(n)
                t_capture = _recorded.get(int(buf.offset))
                if t_render is not None and t_capture is not None:
                    _measure_lag_log({"frame": n, "offset": int(buf.offset),
                                      "lag_ms": round((t_capture - t_render) * 1000, 2),
                                      "sent_ms": round((FRAME_SENT_T.get(n, t_render) - t_render) * 1000, 2),
                                      "pull_ms": round((time.monotonic() - t_render) * 1000, 2)})
            return sample
        GstApp.AppSink.try_pull_sample = _pull


def stamped_rendering_loop(b, camera_name, port):
    """Pollen's rendering_loop, plus the picture number drawn in its top-left corner."""
    import logging
    from reachy_mini.media.gstreamer_udp_camera import GStreamerUDPCamera
    w, h = mj.CAMERA_SIZES[camera_name]
    sender = GStreamerUDPCamera(width=w, height=h, log_level=logging.getLevelName(b.logger.level))
    sender.start()
    renderer = b._get_renderer(camera_name)
    cam = b._get_camera_id(camera_name)
    n = 0
    while not b.should_stop.is_set():
        start_t = time.time()
        FRAME_RENDER_T[n % (1 << FRAME_STAMP_BITS)] = time.monotonic()
        renderer.update_scene(b.data, cam)
        im = renderer.render().copy()
        for i in range(FRAME_STAMP_BITS):
            im[0:48, i * FRAME_STAMP_BLOCK:(i + 1) * FRAME_STAMP_BLOCK] = \
                255 if (n % (1 << FRAME_STAMP_BITS)) >> i & 1 else 0
        sender.send_frame(im)
        FRAME_SENT_T[n % (1 << FRAME_STAMP_BITS)] = time.monotonic()
        n += 1
        time.sleep(max(0, b.rendering_timestep - (time.time() - start_t)))


if os.environ.get("PICKER_RESET_ON_PAUSE", "0") == "1":
    # Diagnostic: Pollen's main forgets the face's last picture position when
    # tracking pauses (the head may move meanwhile); 1.16.0 keeps it and rejects
    # a face elsewhere as a "jump". Reproduce main's behaviour on 1.16.0.
    from reachy_mini.vision import face_tracking as _ft  # noqa: E402
    _orig_set_active = _ft.FaceTracker.set_active
    def _set_active(self, active):
        if not active:
            self._selector = _ft.Tracker()
        return _orig_set_active(self, active)
    _ft.FaceTracker.set_active = _set_active
    print("PICKER_RESET_ON_PAUSE applied", flush=True)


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
        if os.environ.get("FRAME_SYNC_MEASURE", "0") == "1":
            threading.Thread(target=stamped_rendering_loop, args=(b, mj.CAMERA_REACHY, 5005), daemon=True).start()
        else:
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
sys.argv = ["reachy-mini-daemon", "--sim"] + (["--headless"] if HEADLESS else []) + [
            "--scene", scene,
            "--fastapi-port", PORT, "--no-preload-datasets", "--no-nfc",
            "--no-wake-up-on-start", "--log-level", "INFO"]
runpy.run_module("reachy_mini.daemon.app.main", run_name="__main__")
