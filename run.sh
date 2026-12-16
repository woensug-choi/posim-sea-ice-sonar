#!/usr/bin/env bash
# Run inside the pinned POSIM Linux image, with this directory as the working directory.
set -eo pipefail
source /opt/posim_ws/install/setup.bash
model=/opt/posim_ws/src/posim/models/posim_robot_models
export GZ_SIM_RESOURCE_PATH="$model:${GZ_SIM_RESOURCE_PATH:-}"
export GZ_SIM_SYSTEM_PLUGIN_PATH="$PWD/build:$POSIM_WS/install/lib/multibeam_sonar_system:${GZ_SIM_SYSTEM_PLUGIN_PATH:-}"
export POSIM_SONAR_COMPUTE_BACKEND=cpu GZ_PARTITION=ice_$$
export LIBGL_ALWAYS_SOFTWARE=1 LP_NUM_THREADS=3
sdf="$model/description/bluerov2_heavy_multibeam_sonar/model.sdf"
echo "18b86222f4328279a09de9641a253f07e85a0e33313fbc78ab1cdb8825b350ec  $sdf" | sha256sum -c -
if [ "$1" = build ]; then
    gz sim --versions
    python3 -c 'import numpy, scipy.ndimage'
    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
    cmake --build build -j2
    exit
fi
python3 scene.py "$sdf" "$@"
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
cd "$2"
timeout -k 20 "${DEADLINE:-39600}" gz sim -s -r --headless-rendering -v 3 "$PWD/world.sdf" >sim.log 2>&1
test -s complete.txt
if [[ " $* " != *" --flight "* ]]; then
    test -s cloud.bin
    test $(( $(stat -c %s cloud.bin) % 5768 )) -eq 0
fi
