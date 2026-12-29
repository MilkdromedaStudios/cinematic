#!/usr/bin/env bash
# Linux/macOS installer: private Python + Blender inside this folder, nothing system-wide.
set -euo pipefail
cd "$(dirname "$0")"
export UV_PYTHON_INSTALL_DIR="$PWD/.cine/python" UV_CACHE_DIR="${UV_CACHE_DIR:-$PWD/.cine/uv-cache}"
if command -v uv >/dev/null 2>&1; then UV=uv
elif [ -x .cine/bin/uv ]; then UV=.cine/bin/uv
else
  echo "Downloading the uv installer (Python package manager)"
  mkdir -p .cine/bin
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$PWD/.cine/bin" UV_NO_MODIFY_PATH=1 sh
  UV=.cine/bin/uv
fi
[ -x .venv/bin/python ] || "$UV" venv --python 3.13 .venv
echo "Installing Blender and the Python packages (about 400 MB)"
"$UV" pip install --python .venv/bin/python -r requirements.txt --extra-index-url https://download.blender.org/pypi/
rm -rf .cine/uv-cache
chmod +x cine.sh
if [ "$(uname)" = Linux ] && ! .venv/bin/python -c 'import bpy' 2>/tmp/cine-bpy.txt; then
  cat /tmp/cine-bpy.txt
  echo; echo "Blender needs a few system libraries. On Debian/Ubuntu run:"
  echo "  sudo apt-get install -y libx11-6 libxrender1 libxxf86vm1 libxfixes3 libxi6 libxkbcommon0 libsm6 libice6 libgl1 libegl1"
  exit 1
fi
.venv/bin/python -m cine doctor
echo; echo "Ready. Try:  ./cine.sh preview examples/kitchen.cine"
