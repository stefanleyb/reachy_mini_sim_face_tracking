"""Drive the simulated robot: python drive.py SCENARIO OUT.jsonl"""
import json, sys, time, urllib.request
BASE = "http://127.0.0.1:8123"
import os; HERE = os.environ.get("SIM_WORK_DIR") or os.path.dirname(os.path.abspath(sys.argv[0]))
def call(method, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=5))
    except urllib.error.HTTPError as e:
        return {"http_error": e.code, "detail": e.read().decode()[:200]}
def panel(**kw):
    json.dump(kw, open(HERE + "/panel.json", "w"))
def sample(t0, label):
    st = call("GET", "/api/state/full")
    face = call("GET", "/api/media/tracking/face")
    ttp = call("GET", os.environ.get("STATUS_ROUTE", "/api/layers/turn-towards-person/status"))
    return {"t": round(time.time() - t0, 2), "label": label,
            "head_yaw_deg": round(st["head_pose"]["yaw"] * 57.2958, 2) if st.get("head_pose") else None,
            "head_pitch_deg": round(st["head_pose"]["pitch"] * 57.2958, 2) if st.get("head_pose") else None,
            "body_yaw_deg": round(st.get("body_yaw", 0) * 57.2958, 2),
            "face": face, "ttp": ttp,
            "panel": json.load(open(HERE + "/panel.json"))}
def run(steps, out):
    t0 = time.time()
    with open(out, "w") as f:
        for step in steps:
            kind = step[0]
            if kind == "panel": panel(**step[1])
            elif kind == "sweep":  # ["sweep", from_deg, to_deg, seconds, label]: move like a person walking
                a, b, dur, label = step[1], step[2], step[3], step[4]
                start = time.time()
                while (u := (time.time() - start) / dur) < 1.0:
                    panel(az_deg=a + (b - a) * u)
                    f.write(json.dumps(sample(t0, label)) + "\n"); f.flush()
                    time.sleep(0.1)
                panel(az_deg=b)
            elif kind == "call": print(step[1], step[2], call(step[1], step[2], step[3] if len(step) > 3 else None))
            elif kind == "watch":
                end = time.time() + step[1]
                while time.time() < end:
                    f.write(json.dumps(sample(t0, step[2])) + "\n"); f.flush()
                    time.sleep(float(os.environ.get("SAMPLE_S", "0.2")))
if __name__ == "__main__":
    scen = json.load(open(sys.argv[1]))
    run(scen, sys.argv[2])
