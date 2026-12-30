#!/bin/bash
# Rebuild the models and check that every road can be driven. Usage: check.sh PYTHON BLENDER DATA_DIR BUILD_DIR
"$1" pipeline/sweep_points.py "$4" & "$1" pipeline/mesh.py "$3" "$4" land > "$4/land.log" 2>&1 & "$1" pipeline/mesh.py "$3" "$4" city > "$4/city.log" 2>&1 &
wait; cat "$4/land.log" "$4/city.log"
"$2" -b --factory-startup -P pipeline/sweep.py -- "$4" 2>&1 | grep -E 'SWEEP|Error|Traceback'
