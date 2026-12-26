#!/bin/bash
# NVDA under Wine with tvftest.py: try.sh [seconds] [lines of hang.txt]. The scripts of this folder are used from build/win.
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
cd "$ROOT"
export ALSA_CONFIG_PATH=$PWD/build/win/asound.conf PULSE_SERVER=none PIPEWIRE_REMOTE=none
cp build/win/ini build/win/nvdacfg/nvda.ini
export WINEPREFIX=$PWD/build/win/prefix WINEDLLOVERRIDES="winemenubuilder.exe=d" WINEDEBUG=-all HANG=${HANG:-15}
rm -f build/win/nvda.log; timeout 400 xvfb-run -a -s "-screen 0 1024x768x24" build/win/nvpy.sh ${1:-25} "$ROOT/build/win/nv.png"; tail -5 build/win/nvda.out; cat build/win/missing.txt; tail -40 build/win/nvstd.txt; tail -${2:-30} build/win/hang.txt; grep -v "^DEBUG" build/win/nvda.log | tail -60
