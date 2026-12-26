#!/bin/zsh
cd "$(dirname "$0")" || exit 1
/usr/bin/python3 -B bench/speed.py
read -k 1 "?按任意键关闭…"
