import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
step = int(sys.argv[2]) if len(sys.argv) > 2 else 5
for r in rows[::step]:
    t = r["ttp"]; f = r["face"].get("face_target", {})
    aim = t.get("aim", {}); body = t.get("body_offset", {})
    print(f'{r["t"]:6.1f} {r["label"][:22]:22} head {r["head_yaw_deg"]:7.1f} pitch {r["head_pitch_deg"]:6.1f} body {r["body_yaw_deg"]:7.1f}'
          f' | face {str(f.get("detected"))[0]} | aim {aim} | offset {body} | sight {t.get("sightings")} err {t.get("errors")}')
