#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
app=dist/MirrorCheck.app
macos/build.sh --smoke
"$app/Contents/MacOS/MirrorCopilot" "$1" --ocr --bench --pixels --queue-bench >dist/lanes-smoke.log 2>&1 &
pid=$!
trap 'wait "$pid" || true' EXIT
sleep 5
/usr/bin/python3 -B bench/frame_lanes.py "$app" "$1"
wait "$pid"
trap - EXIT
tail -2 dist/lanes-smoke.log
