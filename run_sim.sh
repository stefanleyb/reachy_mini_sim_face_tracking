#!/bin/bash
# Start the simulated robot with the face panel.
#   ./run_sim.sh [local layer 0|1, default 0] [fix camera numbers 1|0, default 1]
# Needs: daemon source in DAEMON_SRC (e.g. an export of v1.15.1), and a Python
# environment with reachy_mini's dependencies in SIM_PYTHON.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
: "${DAEMON_SRC:?set DAEMON_SRC to the daemon src folder}"
: "${SIM_PYTHON:?set SIM_PYTHON to a python with reachy_mini dependencies}"
LAYER_DIR="${LAYER_DIR:-$HERE/../../platform/reachy_mini_daemon_layers/layers/turn_towards_person}"
[ -f "$HERE/astronaut.png" ] || curl -s -m 30 -L -o "$HERE/astronaut.png" \
  https://raw.githubusercontent.com/scikit-image/scikit-image/v0.19.3/skimage/data/astronaut.png
pkill -9 -f "sim_face_tracking/launcher.py" 2>/dev/null; python3 -c "import time; time.sleep(2)"
echo '{"az_deg": 0}' > "$HERE/panel.json"
TTP_LAYER="${1:-0}" FIX_SIM_K="${2:-1}" "$SIM_PYTHON" -I "$HERE/launcher.py" "$DAEMON_SRC" "$LAYER_DIR" 8123 > "$HERE/sim.log" 2>&1 &
python3 "$HERE/wait_ready.py"
