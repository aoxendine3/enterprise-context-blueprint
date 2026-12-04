#!/usr/bin/env bash
# Sophia-Labs launcher for macOS, Linux and ChromeOS (Linux mode).
# First run: sets up a private Python environment in .venv (a few minutes).
# Later runs: starts straight away. Pass --lan to allow phones and tablets.
set -u
cd "$(dirname "$0")" || exit 1

say() { printf '\n%s\n' "$*"; }
pause_exit() { say "$1"; printf 'Press Enter to close.'; read -r _; exit 1; }

PY=""
for cand in python3.13 python3.12 python3.11 python3.10 python3 python; do
  if command -v "$cand" >/dev/null 2>&1 && "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PY="$cand"; break
  fi
done
if [ -z "$PY" ]; then
  if [ "$(uname)" = "Darwin" ]; then
    open "https://www.python.org/downloads/macos/" 2>/dev/null
    pause_exit "Sophia-Labs needs Python 3.10 or newer. We opened the download page: install it, then double-click this launcher again."
  fi
  pause_exit "Sophia-Labs needs Python 3.10 or newer, with venv. On Ubuntu, Debian or ChromeOS: sudo apt install python3 python3-venv. On Fedora: sudo dnf install python3. Then run this launcher again."
fi

if [ ! -x .venv/bin/python ]; then
  say "First run: setting up Sophia-Labs (this takes a few minutes, once)…"
  "$PY" -m venv .venv || pause_exit "Couldn't create the Python environment. On Ubuntu, Debian or ChromeOS run: sudo apt install python3-venv"
fi
VPY=.venv/bin/python
if ! cmp -s requirements.txt .venv/.installed-core 2>/dev/null; then
  "$VPY" -m pip install --quiet --upgrade pip >/dev/null 2>&1
  "$VPY" -m pip install --quiet -r requirements.txt || pause_exit "Installing failed. Check your internet connection and run this launcher again."
  cp requirements.txt .venv/.installed-core
fi
if ! cmp -s requirements-voice.txt .venv/.installed-voice 2>/dev/null; then
  if "$VPY" -m pip install --quiet -r requirements-voice.txt >/dev/null 2>&1; then
    cp requirements-voice.txt .venv/.installed-voice
  else
    say "The natural voice couldn't be installed on this system; Sophia-Labs will use your browser's voice instead."
    cp requirements-voice.txt .venv/.installed-voice
  fi
fi

exec "$VPY" -m sophia_labs "$@"
