#!/usr/bin/env bash
# Builds the container of the help bot with Cog, for CI and the virtual machine:
#   ./build.sh hanziday-help:0.16.0
set -euo pipefail
cd "$(dirname "$0")"

VERSION=v0.23.1
SHA256=c6bf4f89278609b4fcde28a59808bd2b51b559022a9178b08492c910d9dc115d
COG="$HOME/.local/bin/cog-$VERSION"

if [ ! -x "$COG" ]; then
  mkdir -p "$(dirname "$COG")"
  curl -fsSL -o "$COG.part" \
    "https://github.com/replicate/cog/releases/download/$VERSION/cog_Linux_x86_64"
  echo "$SHA256  $COG.part" | sha256sum --check --quiet
  chmod +x "$COG.part"
  mv "$COG.part" "$COG"
fi

python3 model.py   # the model becomes a part of the image
"$COG" build -t "$1"
