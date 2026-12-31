# Shared settings of the tools. Set SJC_WORK or SJC_GAME to use other folders.
WORK=${SJC_WORK:-D:/ac-sjc}; GAME=${SJC_GAME:-D:/SteamLibrary/steamapps/common/assettocorsa}
PY=$WORK/venv/Scripts/python.exe; BLENDER="/c/Program Files/Blender Foundation/Blender 5.3/blender.exe"
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd); PIPE=$REPO/pipeline
case $AREA in centro) TRACK=sjc_centro; MODE=sjc_centro_livre;; routes) TRACK=sjc_rodovias; MODE=sjc_rodovias_livre;; *) echo "unknown area '$AREA': use centro or routes"; exit 1;; esac
OUT=$WORK/build/$AREA; DIST=$OUT/dist
[ "$AREA" = routes ] && { OUT=$WORK/build/city/routes; DIST=$OUT/dist; }
