#!/usr/bin/env bash
# Run inside the pinned POSIM Linux image, with this directory as the working directory.
set -eo pipefail
export GZ_PARTITION=ice_$$
source ./posim_env.bash
if [ "$1" = build ]; then
    gz sim --versions
    python3 -c 'import numpy, scipy.ndimage'
    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
    cmake --build build -j2
    exit
fi
if [[ " $* " == *" --tether "* ]]; then
    test -r "$(ros2 pkg prefix posim_gz_tether)/lib/posim_gz_tether/libTetherSystem.so"
fi
python3 scene.py "$sdf" "$@"
cd "$2"
timeout -k 20 "${DEADLINE:-39600}" gz sim -s -r --headless-rendering -v 3 "$PWD/world.sdf" >sim.log 2>&1
test -s complete.txt
if [[ " $* " == *" --tether "* ]]; then
    test -s cable.csv
    test -s cable.csv.nodes
fi
if [[ " $* " != *" --flight "* ]]; then
    test -s cloud.bin
    test $(( $(stat -c %s cloud.bin) % 5768 )) -eq 0
fi
