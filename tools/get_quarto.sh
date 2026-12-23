#!/usr/bin/env bash
# Download Quarto (with Typst inside) into .tools/, check it and unpack it. Nothing is installed system-wide.
set -euo pipefail
cd "$(dirname "$0")/.."
version=1.8.26
sha=ad8caa6d3aecc3f2b6a4a8fb8296677ef2ef9410a48a3eeba7b1f9a1c91000f0
if [ -x ".tools/quarto-$version/bin/quarto" ]; then exit 0; fi
mkdir -p .tools
file=".tools/quarto-$version.tar.gz"
[ -f "$file" ] || curl -fsSL -o "$file" "https://github.com/quarto-dev/quarto-cli/releases/download/v$version/quarto-$version-linux-amd64.tar.gz"
echo "$sha  $file" | sha256sum -c -
tar -xzf "$file" -C .tools
