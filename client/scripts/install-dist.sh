#!/usr/bin/env bash
# Invoked by the tarball bootstrap at the release's final, absolute path.
set -euo pipefail
RELEASE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
root="${1:?Program root required}"
route="${2:?Download route required}"
container="${3:-}"
source "$RELEASE/client/scripts/runtime-pins.sh"
source /etc/os-release
umask 077
export PATH="$RELEASE/tools/node/bin:$PATH" PYTHONNOUSERSITE=1
export NODE_USE_ENV_PROXY=1
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV PIP_EXTRA_INDEX_URL OSBI_BROWSER_ASSETS OSBI_BROWSER_HOME
if [[ "$route" == atomgit ]]; then
  export OSBI_GITHUB_PROXY="${OSBI_GITHUB_PROXY:-https://ghfast.top}"
  registry=https://registry.npmmirror.com
  pypi=https://mirrors.aliyun.com/pypi/simple/
  apt_mirror=https://mirrors.aliyun.com/ubuntu
else
  registry=https://registry.npmjs.org
  pypi=https://pypi.org/simple
  apt_mirror=https://archive.ubuntu.com/ubuntu
fi
export npm_config_registry="$registry" PIP_INDEX_URL="$pypi"
export PIP_CONFIG_FILE=/dev/null

# Only apt requires elevation. Use a temporary source list, leaving host sources intact.
packages=(ca-certificates git ripgrep libdbus-glib-1-2 libxtst6 libx11-xcb1 libxrandr2 libxdamage1
  libxcomposite1 libxcursor1 libxi6 libnss3 libgbm1 fonts-noto-cjk)
if [[ "${UBUNTU_CODENAME:-${VERSION_CODENAME:-}}" != jammy ]]; then
  packages+=(libgtk-3-0t64 libasound2t64 libxt6t64)
else
  packages+=(libgtk-3-0 libasound2 libxt6)
fi
missing=()
for package in "${packages[@]}"; do
  [[ "$(dpkg-query -W -f='${Status}' "$package" 2>/dev/null || true)" == 'install ok installed' ]] || missing+=("$package")
done
if (( ${#missing[@]} )); then
  command -v sudo >/dev/null || { echo "sudo is needed to install: ${missing[*]}" >&2; exit 1; }
  apt_sources="$(mktemp)"
  trap 'rm -f "$apt_sources"' EXIT
  chmod 644 "$apt_sources"
  codename="${UBUNTU_CODENAME:-${VERSION_CODENAME:?Ubuntu codename required}}"
  printf 'deb %s %s main universe\ndeb %s %s-updates main universe\ndeb %s %s-security main universe\n' \
    "$apt_mirror" "$codename" "$apt_mirror" "$codename" "$apt_mirror" "$codename" > "$apt_sources"
  apt_options=(-o "Dir::Etc::sourcelist=$apt_sources" -o 'Dir::Etc::sourceparts=-')
  proxy_env=()
  for key in https_proxy http_proxy HTTPS_PROXY HTTP_PROXY no_proxy NO_PROXY; do
    [[ -z "${!key:-}" ]] || proxy_env+=("$key=${!key}")
  done
  sudo env "${proxy_env[@]}" DEBIAN_FRONTEND=noninteractive apt-get "${apt_options[@]}" update
  sudo env "${proxy_env[@]}" DEBIAN_FRONTEND=noninteractive apt-get "${apt_options[@]}" install -y --no-install-recommends "${missing[@]}"
  rm -f "$apt_sources"
  trap - EXIT
fi

# Venv scripts contain absolute paths: create them only after the release is placed.
read -r target digest <<< "$(osbi_runtime_pin python linux-x64)"
archive="$RELEASE/tools/python-assets/cpython-${OSBI_PYTHON_VERSION}+${OSBI_PYTHON_BUILD}-${target}-install_only_stripped.tar.gz"
printf '%s  %s\n' "$digest" "$archive" | sha256sum --check --status
mkdir -p "$RELEASE/tools/python-base"
tar -xzf "$archive" -C "$RELEASE/tools/python-base"
"$RELEASE/tools/python-base/python/bin/python3" -m venv "$RELEASE/.venv"
python="$RELEASE/.venv/bin/python"
wheels=("$RELEASE"/wheels/*.whl)
[[ ${#wheels[@]} == 1 && -f "${wheels[0]}" ]] || { echo 'Expected one client wheel.' >&2; exit 1; }
"$python" -m pip install --disable-pip-version-check -c "$RELEASE/requirements.lock" "${wheels[0]}[client]"
"$python" -m pip check
browser="$RELEASE/client/backend/browser"
npm ci --omit=dev --ignore-scripts --no-audit --no-fund --prefix "$browser" --registry="$registry"
export CAMOUFOX_INSTALL_DIR="${CAMOUFOX_INSTALL_DIR:-$HOME/.osbi-browser}"
node "$browser/scripts/install-assets.mjs"

# DSH and bridge dependencies are bundled, including the native DSH runtime.
# Do not replace them through the target machine's npm/network configuration.
node - "$RELEASE/tools/dsh" "$OSBI_DSH_VERSION" "$RELEASE/client/dsh-feishu" <<'JS'
const path = require('node:path');
const fs = require('node:fs');
const { createRequire } = require('node:module');
const root = process.argv[2];
if (require(path.join(root, 'node_modules/@deepseek-ai/dsh/package.json')).version !== process.argv[3])
  throw new Error('Bundled DSH version differs from the runtime pin');
require(path.join(root, 'node_modules/node-addon-require-builtin'));
const bridge = process.argv[4];
for (const file of ['feishu-dsh-bridge.mjs', 'standard-preset.mjs', 'steer-plugin/index.js'])
  if (!fs.existsSync(path.join(bridge, file))) throw new Error(`Missing bundled bridge file: ${file}`);
createRequire(path.join(bridge, 'package.json')).resolve('@larksuiteoapi/node-sdk');
JS
node "$RELEASE/tools/dsh/node_modules/@deepseek-ai/dsh/lib/bin.js" --version
"$python" - "$HOME/.dsh-feishu" "$HOME/Documents/deepseek-harness/default-workspace" <<'PY'
from pathlib import Path
import json, sys
directory, workspace = map(Path, sys.argv[1:])
directory.mkdir(parents=True, exist_ok=True, mode=0o700)
workspace.mkdir(parents=True, exist_ok=True, mode=0o700)
config = directory / 'config.json'
if not config.exists():
    config.write_text(json.dumps({'projects': {'osbi': {'cwd': str(workspace), 'feishu': {
        'appId': '', 'appSecretPath': str(directory / 'app-secret')}}},
        'allowedChats': [], 'groupRequireMention': True}, indent=2) + '\n')
    config.chmod(0o600)
PY

# Preserve user overrides across upgrades. Network proxies are installation-only.
touch "$root/service.env"
chmod 600 "$root/service.env"
unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
mkdir -p "$unit_dir"
units=(osbi-client.service dsh-feishu.service)
declare -A old_units
for unit in "${units[@]}"; do
  old_units[$unit]=''
  if [[ -f "$unit_dir/$unit" ]]; then old_units[$unit]="$(cat "$unit_dir/$unit")"; fi
done
old_release="$(readlink "$root/current" 2>/dev/null || true)"

# systemd has its own quoting, percent specifiers and dollar expansion rules.
quote() {
  local value="${1//\\/\\\\}"
  value="${value//\"/\\\"}"
  value="${value//%/%%}"
  printf '"%s"' "$value"
}
new_unit="$RELEASE/osbi-client.service"
{
  printf '%s\n' '[Unit]' 'Description=OSBI local client backend' 'After=graphical-session.target' '' '[Service]' 'Type=exec'
  printf 'WorkingDirectory=%s/current\n' "${root//%/%%}"
  for assignment in \
    "PATH=$root/current/tools/node/bin:$root/current/.venv/bin:/usr/local/bin:/usr/bin:/bin" \
    "OSBI_BROWSER_NODE=$root/current/tools/node/bin/node" \
    "OSBI_BROWSER_ROOT=$root/current/client/backend/browser" \
    "CAMOUFOX_INSTALL_DIR=$CAMOUFOX_INSTALL_DIR" 'PYTHONNOUSERSITE=1'; do
    printf 'Environment=%s\n' "$(quote "$assignment")"
  done
  [[ -z "$container" || "$container" == none ]] || printf 'Environment=%s\n' "$(quote "WECHAT_LINUX_CONTAINER_CONTAINER=$container")"
  printf 'EnvironmentFile=%s/service.env\n' "${root//%/%%}"
  # The desktop imports its environment after the lingering user manager starts.
  printf '%s\n' 'ExecStartPre=/bin/sh -c '\''i=0; while [ "$$i" -lt 30 ]; do systemctl --user show-environment | grep -qE "^(DISPLAY|WAYLAND_DISPLAY)=" && exit 0; sleep 1; i=$$((i+1)); done; exit 0'\'''
  printf 'ExecStart=%s serve\n' "$(quote "$root/current/.venv/bin/osbi-client")"
  printf '%s\n' 'Restart=on-failure' 'RestartSec=5' 'TimeoutStopSec=60' 'KillMode=control-group' 'UMask=0077' '' '[Install]' 'WantedBy=default.target'
} > "$new_unit"

{
  printf '%s\n' '[Unit]' 'Description=DeepSeek Harness web profile (Web + Feishu)' 'After=osbi-client.service' '' '[Service]' 'Type=exec'
  printf 'WorkingDirectory=%s/current/client/dsh-feishu\n' "${root//%/%%}"
  for assignment in \
    "PATH=$root/current/tools/node/bin:$root/current/.venv/bin:/usr/local/bin:/usr/bin:/bin" \
    "DSH_HOME=$HOME/.dsh" "DSH_INSTALL_DIR=$root/current/tools/dsh/node_modules/@deepseek-ai/dsh" \
    "FEISHU_DSH_CONFIG=$HOME/.dsh-feishu/config.json" "FEISHU_DSH_LOG_DIR=$HOME/.dsh-feishu/logs"; do
    printf 'Environment=%s\n' "$(quote "$assignment")"
  done
  printf 'EnvironmentFile=%s/service.env\n' "${root//%/%%}"
  printf 'ExecStart=%s %s\n' "$(quote "$root/current/tools/node/bin/node")" \
    "$(quote "$root/current/client/scripts/deepseek-harness/feishu-service.mjs")"
  printf '%s\n' 'Restart=on-failure' 'RestartSec=5' 'TimeoutStopSec=60' 'KillMode=control-group' 'UMask=0077' '' '[Install]' 'WantedBy=default.target'
} > "$RELEASE/dsh-feishu.service"

completed=0
services_changed=0
new_link="$root/.current-$$"
rollback() {
  local status=$?
  [[ "$completed" == 0 ]] || return 0
  trap - EXIT
  echo 'Installation failed; restoring the previous program and user units.' >&2
  rm -f "$new_link"
  if [[ "$services_changed" == 1 ]]; then
    systemctl --user stop "${units[@]}" || true
    rm -f "$root/current"
    [[ -z "$old_release" ]] || ln -s "$old_release" "$root/current"
  fi
  for unit in "${units[@]}"; do
    if [[ -n "${old_units[$unit]}" ]]; then
      printf '%s\n' "${old_units[$unit]}" > "$unit_dir/$unit"
    else
      systemctl --user disable "$unit" || true
      rm -f "$unit_dir/$unit"
    fi
  done
  systemctl --user daemon-reload || true
  if [[ "$services_changed" == 1 ]]; then
    systemctl --user reset-failed "${units[@]}" || true
    for unit in "${units[@]}"; do
      [[ -z "${old_units[$unit]}" ]] || systemctl --user start "$unit" || true
    done
  fi
  return "$status"
}
trap rollback EXIT

# Create the Feishu user unit before installing skills, as well as the backend unit.
# Existing processes continue running until all preparation has succeeded.
for unit in "${units[@]}"; do cp "$RELEASE/$unit" "$unit_dir/$unit"; done
DSH_HOME="$HOME/.dsh" "$python" "$RELEASE/client/scripts/deepseek-harness/install.py" --home "$HOME/.dsh"

# Import the current desktop session without hardcoding DISPLAY=:0.
desktop=()
for key in DISPLAY WAYLAND_DISPLAY XAUTHORITY XDG_RUNTIME_DIR DBUS_SESSION_BUS_ADDRESS; do
  [[ -z "${!key:-}" ]] || desktop+=("$key")
done
if (( ${#desktop[@]} )); then systemctl --user import-environment "${desktop[@]}"; fi
# Keep the user manager and backend running after the last login session exits.
if [[ "$(loginctl show-user "$(id -u)" --property=Linger --value)" != yes ]]; then
  loginctl enable-linger "$(id -un)" || sudo loginctl enable-linger "$(id -un)"
fi

# Keep the old installation runnable until every dependency and asset is ready.
ln -s "$RELEASE" "$new_link"
services_changed=1
for unit in "${units[@]}"; do
  systemctl --user stop "$unit" 2>/dev/null || [[ -z "${old_units[$unit]}" ]]
done
mv -Tf "$new_link" "$root/current"
systemctl --user daemon-reload
systemctl --user enable "${units[@]}"
systemctl --user reset-failed "${units[@]}"
systemctl --user restart "${units[@]}"
sleep 2
for unit in "${units[@]}"; do systemctl --user is-active --quiet "$unit"; done
completed=1
trap - EXIT
printf '\nInstalled and started: http://127.0.0.1:8781/settings\n'
printf '%s\n' 'Manage: systemctl --user {status|start|stop|restart} osbi-client.service dsh-feishu.service' \
  'Logs: journalctl --user -u osbi-client.service -u dsh-feishu.service -f' \
  'Configure Feishu: ~/.dsh-feishu/config.json and its app-secret file.'
