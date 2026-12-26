#!/bin/sh
# Windows Python 3.13 that sees only NVDA's own modules: run.sh script.py args...
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
export WINEPREFIX=$ROOT/build/win/prefix WINEDEBUG=-all WINEDLLOVERRIDES="winemenubuilder.exe=d" PYTHONIOENCODING=utf-8 PYTHONUTF8=${UTF8-0} PYTHONDONTWRITEBYTECODE=1
exec wine "$ROOT"/build/win/pynvda/python.exe "$@"
