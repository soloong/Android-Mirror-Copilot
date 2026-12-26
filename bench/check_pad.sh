#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
app=dist/MirrorCheck.app
macos/build.sh --smoke
"$app/Contents/MacOS/MirrorCopilot" "$1" --ocr --bench --pixels >dist/100-smoke.log 2>&1 &
pid=$!
trap 'wait "$pid" || true' EXIT
sleep 4
/usr/bin/python3 -B bench/vision_pad.py "$app" "$1" --analysis
/usr/bin/python3 -B bench/vision_pad.py "$app" "$1"
wait "$pid"
trap - EXIT
tail -2 dist/100-smoke.log
