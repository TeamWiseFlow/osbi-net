#!/usr/bin/env bash
# Build a client-only Ubuntu amd64 distribution from official upstream sources.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
source "$ROOT/client/scripts/runtime-pins.sh"
tag="${1:?Usage: build-dist.sh TAG OUTPUT_DIRECTORY}"
[[ "$tag" =~ ^v[0-9][A-Za-z0-9._-]*$ ]] || { echo 'Invalid release tag.' >&2; exit 2; }
output="$(mkdir -p "${2:?Output directory required}" && cd "$2" && pwd)"
stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT
pkg="$stage/package"
mkdir -p "$pkg/tools/node" "$pkg/tools/python-assets" "$pkg/wheels" "$pkg/client/backend"
export PIP_INDEX_URL=https://pypi.org/simple
export npm_config_registry=https://registry.npmjs.org
export PYTHONNOUSERSITE=1
unset PIP_EXTRA_INDEX_URL OSBI_GITHUB_PROXY

fetch() {
  curl --fail --location --proto '=https' --proto-redir '=https' --retry 3 \
    --connect-timeout 20 --speed-time 60 --speed-limit 1024 -o "$2" "$1"
  printf '%s  %s\n' "$3" "$2" | sha256sum --check --status
}
node_archive="node-v${OSBI_NODE_VERSION}-linux-x64.tar.gz"
fetch "https://nodejs.org/dist/v${OSBI_NODE_VERSION}/$node_archive" "$stage/node.tar.gz" "$(osbi_runtime_pin node linux-x64)"
tar -xzf "$stage/node.tar.gz" --strip-components=1 -C "$pkg/tools/node"
read -r target digest <<< "$(osbi_runtime_pin python linux-x64)"
python_archive="cpython-${OSBI_PYTHON_VERSION}+${OSBI_PYTHON_BUILD}-${target}-install_only_stripped.tar.gz"
fetch "https://github.com/astral-sh/python-build-standalone/releases/download/${OSBI_PYTHON_BUILD}/$python_archive" \
  "$pkg/tools/python-assets/$python_archive" "$digest"
mkdir "$stage/python-base"
tar -xzf "$pkg/tools/python-assets/$python_archive" -C "$stage/python-base"
python="$stage/python-base/python/bin/python3"

# Build a wheel without either server package or server entry point.
mkdir "$stage/source"
cp "$ROOT/pyproject.toml" "$stage/source/"
cp -a "$ROOT/contracts" "$stage/source/"
mkdir -p "$stage/source/client/backend"
cp -a "$ROOT/client/backend/osbi_client" "$ROOT/client/backend/hunters" "$stage/source/client/backend/"
"$python" - "$stage/source/pyproject.toml" <<'PY'
from pathlib import Path
import sys
path = Path(sys.argv[1])
text = path.read_text().replace('osbi-server = "wiseflow_server.__main__:main"\n', '')
text = text.replace('"contracts", "server", "client/backend"', '"contracts", "client/backend"')
path.write_text(text)
PY
"$python" -m pip wheel --no-deps --wheel-dir "$pkg/wheels" "$stage/source"
cp "$ROOT/requirements.lock" "$pkg/"
cp -a "$ROOT/client/scripts" "$ROOT/client/skills" "$pkg/client/"
cp "$ROOT/client/README.md" "$ROOT/client/README.zh-CN.md" "$pkg/client/"
cp "$ROOT/LICENSE" "$pkg/"

# Bundle the reviewed bridge revision, including its upstream fixes.
fetch "https://codeload.github.com/$OSBI_FEISHU_REPOSITORY/tar.gz/$OSBI_FEISHU_COMMIT" \
  "$stage/codes.tar.gz" "$OSBI_FEISHU_ARCHIVE_SHA256"
mkdir "$stage/codes"
tar -xzf "$stage/codes.tar.gz" --strip-components=1 -C "$stage/codes"
cp -a "$stage/codes/dsh-feishu" "$pkg/client/dsh-feishu"
cp "$stage/codes/LICENSE" "$pkg/client/dsh-feishu/LICENSE"

# Build production DSH/bridge dependencies with the exact bundled Node runtime.
# Keep lifecycle scripts enabled for DSH's native runtime. Never copy host caches.
export PATH="$pkg/tools/node/bin:$PATH"
mkdir -p "$pkg/tools/dsh"
cp "$ROOT/client/scripts/deepseek-harness/"package*.json "$pkg/tools/dsh/"
npm ci --omit=dev --no-audit --no-fund --prefix "$pkg/tools/dsh"
node "$pkg/tools/dsh/node_modules/@deepseek-ai/dsh/lib/bin.js" --version
npm ci --omit=dev --ignore-scripts --no-audit --no-fund --prefix "$pkg/client/dsh-feishu"
npm test --prefix "$pkg/client/dsh-feishu"

# Ship compiled browser JS and lockfiles; create the Python venv on target.
browser="$pkg/client/backend/browser"
mkdir -p "$browser"
for item in package.json package-lock.json tsconfig.json assets.lock.json asset-locks scripts src bridge data LICENSE THIRD_PARTY_NOTICES.md; do
  cp -a "$ROOT/client/backend/browser/$item" "$browser/"
done
npm ci --ignore-scripts --no-audit --no-fund --prefix "$browser"
npm run build --prefix "$browser"
node "$pkg/client/scripts/prepare-dist-data.mjs"
rm -rf "$browser/node_modules" "$browser/src" "$browser/tsconfig.json"
find "$pkg" -type d -name __pycache__ -prune -exec rm -rf {} +
TAG="$tag" COMMIT="$(git -C "$ROOT" rev-parse HEAD)" FEISHU_REPOSITORY="$OSBI_FEISHU_REPOSITORY" FEISHU_COMMIT="$OSBI_FEISHU_COMMIT" DSH_VERSION="$OSBI_DSH_VERSION" "$python" - "$pkg/build-info.json" <<'PY'
import json, os, sys
from pathlib import Path
Path(sys.argv[1]).write_text(json.dumps({"tag": os.environ["TAG"], "commit": os.environ["COMMIT"],
    "platform": "ubuntu-amd64", "format": 2, "dshVersion": os.environ["DSH_VERSION"],
    "bundledDshRuntime": True, "bundledFeishuDependencies": True,
    "feishuRepository": os.environ["FEISHU_REPOSITORY"], "feishuCommit": os.environ["FEISHU_COMMIT"]}, indent=2) + "\n")
PY
asset="osbi-client-${tag}-ubuntu-amd64.tar.gz"
tar -czf "$output/$asset" -C "$pkg" .
(cd "$output" && sha256sum "$asset" > "$asset.sha256")
printf 'Built %s\n' "$output/$asset"
