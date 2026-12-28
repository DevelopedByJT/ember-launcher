#!/usr/bin/env bash
# Starts Ember. The first run also sets up what it needs, inside this folder only.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

if ! cmp -s requirements.txt .venv/installed.txt; then
    echo "Setting up Ember. This takes a minute or two, and only happens after an update."
    python3 -m venv .venv || { echo "Ember needs Python's venv part. On Ubuntu or Debian: sudo apt install python3-venv"; exit 1; }
    # --require-hashes refuses any download that isn't exactly the version Ember was tested with.
    .venv/bin/python -m pip install --quiet --disable-pip-version-check --require-hashes -r requirements.txt
    cp requirements.txt .venv/installed.txt
fi
exec .venv/bin/python -m ember "$@"
