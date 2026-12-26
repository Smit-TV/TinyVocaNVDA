#!/bin/sh
# Put the changed sources into dist/stage for the tests, without building everything again.
set -e
cd "$(dirname "$0")/.."
rm -rf dist/stage/synthDrivers dist/stage/globalPlugins
cp -r addon/synthDrivers addon/globalPlugins dist/stage/
cp -r addon/data android/data dist/stage/
cp -r android/python/. dist/stage/lib/
find dist/stage -name __pycache__ -prune -exec rm -rf {} +
