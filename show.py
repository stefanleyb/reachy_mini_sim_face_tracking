import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
step = int(sys.argv[2]) if len(sys.argv) > 2 else 5
print("   t  phase                     face@  head  pitch  body | seen  aim  turn offset controller")
for r in rows[::step]:
    t = r["ttp"]; f = r["face"].get("face_target", {}); p = r.get("panel", {})
    face_at = "gone" if p.get("dist", 0.6) > 2 else f'{p.get("az_deg", 0):5.0f}'
    print(f'{r["t"]:5.1f} {r["label"][:24]:24} {face_at:>6} {r["head_yaw_deg"]:6.1f} {r["head_pitch_deg"]:5.1f} {r["body_yaw_deg"]:6.1f} |'
          f' {"yes" if f.get("detected") else " - "}  {t.get("aim_deg", 0):5.1f} {t.get("head_turn_deg", 0):5.1f} {t.get("body_offset_deg", 0):6.1f} {t.get("body_controller", "")} {t.get("head_mode", "")}')
