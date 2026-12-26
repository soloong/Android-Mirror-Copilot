#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ -x python/bin/python3 ]; then exec python/bin/python3 -E -s -B desktop.py --desktop-ocr; fi
exec python3 -B desktop.py --desktop-ocr
