#!/bin/bash
# Simulate traffic at several places at once: sim_all.sh BUILD_DIR ENGINE_DIR SECONDS "x z" "x z" ...
P=${PYTHON:-/d/ac-sjc/venv/Scripts/python.exe}; b=$1 e=$2 t=$3; shift 3
for q in "$@"; do timeout 110 $P "$(dirname "$0")/simulate.py" $b $e $q $t & done; wait
