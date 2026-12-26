#!/bin/zsh
set -eu
root=${0:A:h}
python="$root/../python-$(uname -m)/bin/python3"
if [[ ! -x "$python" ]]; then python=python3; fi
exec "$python" -E -s -B "$root/android-copilot" "$@"
