#!/bin/sh
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
W=Z:$ROOT
export TINY_VOCA_FAST_DATA=$W/build/win/voices
exec $(dirname $0)/run.sh $W/build/win/same.py $W/dist/stage $1 $2 $W/build/win/same-win-$1.json $W/android/translations
