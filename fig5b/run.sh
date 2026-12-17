#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 2 || -z $1 || -z $2 ]]; then
    echo "Usage: $0 INPUT_DIR OUTPUT_DIR" >&2
    exit 2
fi
cd "$(dirname "$0")/.."
export H="$1/2020-05-05.npz" CURRENT="$1/flow.txt" D="$2" R="$2/work"
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export MPLCONFIGDIR="$R/mplconfig"
for input in "$H" "$CURRENT"; do
    [[ -r "$input" ]] || { echo "Cannot read $input" >&2; exit 1; }
done
mkdir -p "$(dirname "$D")"
mkdir "$D"
mkdir "$R" "$D/outputs"

python fig5b/grid.py
python fig5b/quality.py record
python fig5b/match.py
python fig5b/quality.py constant
python fig5b/clock_audit.py
for radius in 300 310; do
    policies=(fixed adaptive)
    if [[ $radius == 300 ]]; then policies+=(constant uniform); fi
    for policy in "${policies[@]}"; do
        for seed in 0 1 2; do
            python fig5b/drive.py "$policy" "$radius" "$seed"
        done
    done
done
for stage in diagnose analyze prefix_stats maps section chart export; do
    python "fig5b/$stage.py"
done
