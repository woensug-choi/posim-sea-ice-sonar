#!/usr/bin/env bash
# Usage inside POSIM: bash capture.sh MISSION OUTPUT TIME_SECONDS [--clear]
set -eo pipefail
source /opt/posim_ws/install/setup.bash
models=/opt/posim_ws/src/posim/models
export GZ_SIM_RESOURCE_PATH="$models/posim_robot_models:$models/posim_sensor_models:${GZ_SIM_RESOURCE_PATH:-}"
export GZ_PARTITION="iceview_$$" LIBGL_ALWAYS_SOFTWARE=1 LP_NUM_THREADS=3
python3 capture.py "$@"
for name in floe survey mount; do
    timeout 40 gz topic -e -t /view/$name >/dev/null 2>"$2/$name.log" &
done
timeout -k 3 65 gz sim -s -r --headless-rendering -v 4 --iterations 680 "$2/view.sdf" >"$2/view.log" 2>&1
for name in floe survey mount; do
    cp "$2"/camera_${name}*_2.png "$2/$name.png"
    test -s "$2/$name.png"
done
