"""Step 4 check: stream head commands carrying "frame" and "in_control".

    python stream_fields.py OUT.jsonl

Talks to the simulated daemon the way Pollen's Python toolkit does (WebSocket
/ws/sdk), adding the aim-frames fields next to Pollen's "type". Steps:

1. wake up, tracking on, face walks to 35 degrees;
2. 3 s: the app streams a nod (pitch +-10 degrees) with frame "towards" and
   in_control true;
3. 1 s: nothing sent (the control lease lapses after 0.5 s);
4. 2 s: the same nod without the fields (back to the default frame, absolute);
5. back to sleep.

Expected (aim-frames PLAN, step 4): in 2 the head faces 35 and nods; status shows
frame "towards" and a lease; in 3 the lease is gone; in 4 the frame is "absolute"
(stock tracking aims at the face, the app's nod is not added).
"""
import asyncio
import json
import math
import os
import sys
import time

import websockets

from drive import call, panel, sample

WS = "ws://127.0.0.1:8123/ws/sdk"
STATUS = "/api/layers/aim-frames/status"
RATE_HZ = 30


def pose(pitch_rad: float) -> list[float]:
    c, s = math.cos(pitch_rad), math.sin(pitch_rad)
    return [c, 0, s, 0, 0, 1, 0, 0, -s, 0, c, 0, 0, 0, 0, 1]


def row(t0: float, label: str) -> dict:
    out = sample(t0, label)
    out.pop("ttp", None)
    st = call("GET", STATUS)
    out["aim"] = {k: st.get(k) for k in ("frame", "default_frame", "frame_weights", "move_reason",
                                         "lease_remaining_s", "command_fields")}
    return out


async def stream(ws, seconds: float, fields: dict, t0: float, label: str, rows: list) -> None:
    start = time.time()
    next_sample = start
    while (now := time.time()) - start < seconds:
        nod = math.radians(10) * math.sin(2 * math.pi * 0.5 * (now - start))
        await ws.send(json.dumps({"type": "set_target", "head": pose(nod), **fields}))
        if now >= next_sample:
            rows.append(await asyncio.to_thread(row, t0, label))
            next_sample += 0.25
        await asyncio.sleep(1 / RATE_HZ)


async def main(out_path: str) -> None:
    rows: list = []
    t0 = time.time()
    panel(az_deg=0)
    call("POST", "/api/move/play/wake_up")
    await asyncio.sleep(4)
    call("POST", "/api/media/tracking/enable", {"weight": 1.0})
    for az in range(0, 36, 5):
        panel(az_deg=az)
        await asyncio.sleep(0.3)
    await asyncio.sleep(3)
    rows.append(row(t0, "face at 35, nothing streamed"))
    async with websockets.connect(WS) as ws:
        await stream(ws, 3.0, {"frame": "towards", "in_control": True}, t0, "nod, towards + in_control", rows)
        for _ in range(4):
            await asyncio.sleep(0.25)
            rows.append(row(t0, "silence"))
        await stream(ws, 2.0, {}, t0, "nod, no fields", rows)
    call("POST", "/api/move/play/goto_sleep")
    await asyncio.sleep(4)
    rows.append(row(t0, "asleep"))
    with open(out_path, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
