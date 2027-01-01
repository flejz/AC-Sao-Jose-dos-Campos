# Shared settings of the tools. Set SJC_WORK, SJC_GAME or SJC_BLENDER to use other folders.
WORK=${SJC_WORK:-D:/ac-sjc}; GAME=${SJC_GAME:-D:/SteamLibrary/steamapps/common/assettocorsa}
PY=$WORK/venv/Scripts/python.exe; BLENDER=${SJC_BLENDER:-/c/Program Files/Blender Foundation/Blender 5.3/blender.exe}
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd); PIPE=$REPO/pipeline
case $AREA in slice) TRACK=sjc_estrada_velha; MODE=sjc_transito_livre;; centro) TRACK=sjc_centro; MODE=sjc_centro_traffic;; routes) TRACK=sjc_rodovias; MODE=sjc_rodovias_livre;; *) [ -n "$AREA" ] && grep -q "\"$AREA\": (-" "$PIPE/network.py" || { echo "unknown area '$AREA': see REGIONS in pipeline/network.py"; exit 1; }; TRACK=sjc_$AREA; MODE=sjc_${AREA}_traffic;; esac
OUT=$WORK/build/$AREA; DIST=$OUT/dist
[ "$AREA" = routes ] && { OUT=$WORK/build/city/routes; DIST=$OUT/dist; }
