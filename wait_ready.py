"""Wait until the simulated daemon answers on port 8123."""
import json
import time
import urllib.request

state = {}
for _ in range(60):
    try:
        state = json.load(urllib.request.urlopen("http://127.0.0.1:8123/api/daemon/status", timeout=2))
        if state.get("state") in ("running", "error"):
            break
    except Exception:
        pass
    time.sleep(1)
print("daemon:", state.get("state"), state.get("error"))
