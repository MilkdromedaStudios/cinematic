#!/usr/bin/env bash
# Run the engine. Without arguments it waits for pasted scene code.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
[ -x "$here/.venv/bin/python" ] || { echo "Run ./install.sh first."; exit 1; }
PYTHONPATH="$here${PYTHONPATH:+:$PYTHONPATH}" exec "$here/.venv/bin/python" -m cine "$@"
