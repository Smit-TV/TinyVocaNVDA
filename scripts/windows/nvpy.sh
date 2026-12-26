#!/bin/sh
# nv.sh <seconds> <picture>: NVDA in the separate Wine place, on a screen of its own
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
R=$ROOT/build/win; export TVF_WIN="Z:$R"; cd "$R/nvda/\$PLUGINSDIR/app"
wine ../../../pynvda/python.exe Z:$R/nvpy.py > $R/nvda.out 2>&1 &
for i in $(seq $1); do sleep 1; grep -qs ^END $R/result.txt && break; done; import -window root $2 2>/dev/null || xwd -root -out $2
wineserver -k; wait
