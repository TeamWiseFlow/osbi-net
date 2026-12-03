#!/usr/bin/env bash
# Deploy one DeepSeek Harness `web` profile serving Web UI + Feishu.
#
# This is the OSBI deployment entry point for dsh-feishu. It replaces the old
# two-profile layout (web + acp) and the standalone dsh-feishu installer:
#   1. remove the existing user dsh-feishu.service;
#   2. install pinned DSH (0.2.2-rc.5) unless already present;
#   3. repair ~/.dsh/profiles/web (add the ACP bundle and managed overlay
#      with OSBI MCP + ACP + steer + Web host); user config is preserved;
#   4. install the bridge from AtomGit (or a local path);
#   5. enable one user service that runs the bridge, which spawns the single
#      dsh process.
#
# Usage:
#   bash deploy-dsh-feishu.sh
#   bash deploy-dsh-feishu.sh --source ~/codes
#   bash deploy-dsh-feishu.sh --source https://atomgit.com/wiseflow/codes.git
#   bash deploy-dsh-feishu.sh --target ~/codes/dsh-feishu --dsh-home ~/.dsh
#
# WARNING: step 1 stops and deletes the current dsh-feishu.service. Run from a
# terminal, not from the Feishu session that the service hosts.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../../.." && pwd)"

DSH_VERSION="0.2.2-rc.5"
SOURCE="${DSH_FEISHU_SOURCE:-https://atomgit.com/wiseflow/codes.git}"
REF="${DSH_FEISHU_REF:-feat/dsh}"
TARGET="${DSH_FEISHU_TARGET:-$HOME/codes/dsh-feishu}"
DSH_HOME="${DSH_HOME:-$HOME/.dsh}"
DSH_RUNTIME="${DSH_RUNTIME:-$HOME/.local/share/dsh-feishu/dsh}"
CONFIG="${FEISHU_DSH_CONFIG:-$HOME/.dsh-feishu/config.json}"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
SERVICE="dsh-feishu.service"
PORT="${DSH_FEISHU_PORT:-3080}"
OSBI_MCP="$PROJECT_ROOT/.venv/bin/osbi-mcp"
NPM_REGISTRY="${NPM_REGISTRY:-https://registry.npmmirror.com}"
export npm_config_registry="$NPM_REGISTRY"
export npm_config_replace_registry_host=always

usage() {
  cat <<'EOF'
用法: bash deploy-dsh-feishu.sh [选项]

  --source <本地目录|git-url>  桥接代码来源。默认 AtomGit feat/dsh 的 dsh-feishu/
   --target <目录>              安装目录，默认 ~/codes/dsh-feishu
   --dsh-home <目录>            DSH Home，默认 ~/.dsh
   --ref <分支>                 git 来源的分支，默认 feat/dsh
   --dry-run                    只检查并打印计划，不改文件/服务
  -h, --help                   显示帮助

环境变量: DSH_FEISHU_SOURCE / DSH_FEISHU_TARGET / DSH_HOME / DSH_RUNTIME /
          FEISHU_DSH_CONFIG / DSH_FEISHU_PORT / NPM_REGISTRY
EOF
}

say() { printf '\n==> %s\n' "$*"; }
die() { printf '错误: %s\n' "$*" >&2; exit 1; }

expand_path() {
  case "$1" in
    "~") printf '%s\n' "$HOME" ;;
    "~/"*) printf '%s\n' "$HOME/${1:2}" ;;
    *) printf '%s\n' "$1" ;;
  esac
}

need() {
  command -v "$1" >/dev/null 2>&1 || die "缺少命令: $1"
}

DRY_RUN=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --source) [[ $# -ge 2 ]] || die "--source 缺少参数"; SOURCE="$2"; shift 2 ;;
    --target) [[ $# -ge 2 ]] || die "--target 缺少参数"; TARGET="$2"; shift 2 ;;
    --dsh-home) [[ $# -ge 2 ]] || die "--dsh-home 缺少参数"; DSH_HOME="$2"; shift 2 ;;
    --ref) [[ $# -ge 2 ]] || die "--ref 缺少参数"; REF="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "未知参数: $1" ;;
  esac
done

TARGET="$(expand_path "$TARGET")"
DSH_HOME="$(expand_path "$DSH_HOME")"
DSH_RUNTIME="$(expand_path "$DSH_RUNTIME")"
CONFIG="$(expand_path "$CONFIG")"
SOURCE="$(expand_path "$SOURCE")"
[[ "$PORT" =~ ^[0-9]+$ ]] || die "DSH_FEISHU_PORT 必须是数字: $PORT"

need node
need npm
need git
need tar
need systemctl
need loginctl
[[ -x "$OSBI_MCP" ]] || die "找不到 OSBI MCP: $OSBI_MCP（先运行 client/scripts/install.sh）"

node -e '
const [major, minor] = process.versions.node.split(".").map(Number);
if (major < 24 || (major === 24 && minor < 9)) {
  console.error(`需要 Node >= 24.9，当前 ${process.version}`);
  process.exit(1);
}
' || die "Node 版本不满足 DSH 0.2.2-rc.5 的要求"

systemctl --user show-environment >/dev/null 2>&1 \
  || die "无法连接 systemctl --user；请在目标用户的登录会话中运行"

TMP_DIR=""
cleanup() { [[ -z "$TMP_DIR" ]] || rm -rf -- "$TMP_DIR"; }
trap cleanup EXIT

plan() {
  if [[ "$DRY_RUN" == 1 ]]; then printf '[dry] %s\n' "$*"; fi
}
run_or_plan() {
  if [[ "$DRY_RUN" == 1 ]]; then printf '[dry]'; printf ' %q' "$@"; printf '\n'; else "$@"; fi
}

PROFILE_NAME="web"
PROFILE_DIR="$DSH_HOME/profiles/$PROFILE_NAME"
DSH_INSTALL_DIR="$DSH_RUNTIME/node_modules/@deepseek-ai/dsh"
DSH_BIN="$DSH_INSTALL_DIR/lib/bin.js"
LOG_DIR="$HOME/.dsh-feishu/logs"
OVERLAY="$PROFILE_DIR/dsh-feishu.patch.yml"

say "目标"
printf '  bridge:  %s\n' "$TARGET"
printf '  DSH:     %s\n' "$DSH_RUNTIME"
printf '  profile: %s\n' "$PROFILE_DIR"
printf '  unit:    %s/%s\n' "$UNIT_DIR" "$SERVICE"

if [[ "$DRY_RUN" == 1 ]]; then
  say "dry-run: 只检查环境，不修改文件或服务"
  printf '  OSBI MCP: %s\n' "$OSBI_MCP"
  printf '  source:   %s\n' "$SOURCE"
  exit 0
fi

# 0. Resolve and validate the bridge source before stopping the current
#    service, so a missing/stale source cannot leave Feishu offline.
say "预检 bridge 来源"
SRC=""
if [[ -d "$SOURCE" ]]; then
  if [[ -f "$SOURCE/feishu-dsh-bridge.mjs" ]]; then
    SRC="$SOURCE"
  elif [[ -f "$SOURCE/dsh-feishu/feishu-dsh-bridge.mjs" ]]; then
    SRC="$SOURCE/dsh-feishu"
  else
    die "本地来源中找不到 dsh-feishu: $SOURCE"
  fi
elif [[ "$SOURCE" =~ ^(https?|ssh|git):// || "$SOURCE" =~ ^git@ ]]; then
  TMP_DIR="$(mktemp -d)"
  say "克隆 $SOURCE ($REF)"
  git -c advice.detachedHead=false clone --depth 1 --branch "$REF" "$SOURCE" "$TMP_DIR/codes"
  SRC="$TMP_DIR/codes/dsh-feishu"
else
  die "无法识别的来源: $SOURCE"
fi
[[ -f "$SRC/feishu-dsh-bridge.mjs" ]] || die "来源目录不完整: $SRC"
grep -q -- "'--profile', 'web'" "$SRC/feishu-dsh-bridge.mjs" \
  || die "来源 bridge 不是单 web-profile 版本；请推送 feat/dsh 或使用 --source 指向本地新代码"

# 1. Remove the existing same-name user service (and its drop-ins). This stops
#    the old bridge, its ACP child and the current Feishu turn.
say "清理旧用户服务 $SERVICE"
systemctl --user stop "$SERVICE" >/dev/null 2>&1 || true
systemctl --user disable "$SERVICE" >/dev/null 2>&1 || true
rm -f -- "$UNIT_DIR/$SERVICE"
rm -rf -- "$UNIT_DIR/$SERVICE.d"
systemctl --user daemon-reload
systemctl --user reset-failed "$SERVICE" >/dev/null 2>&1 || true

# 2. Install the pinned DSH runtime under the user's home. Reuse an exact
#    version match; otherwise npm replaces it with the pin.
say "安装 DSH $DSH_VERSION（已安装则跳过）"
mkdir -p -- "$DSH_RUNTIME"
if node - "$DSH_INSTALL_DIR/package.json" "$DSH_VERSION" <<'NODE'
const fs = require('node:fs');
try {
  const pkg = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  process.exit(pkg.version === process.argv[3] ? 0 : 1);
} catch { process.exit(1); }
NODE
then
  echo "已安装 $DSH_VERSION，跳过"
else
  run_or_plan npm install --prefix "$DSH_RUNTIME" --no-audit --no-fund --save-exact --registry="$NPM_REGISTRY" "@deepseek-ai/dsh@$DSH_VERSION"
fi
[[ -f "$DSH_BIN" ]] || die "DSH 安装后找不到 $DSH_BIN"
node - "$DSH_INSTALL_DIR/package.json" "$DSH_VERSION" <<'NODE'
const fs = require('node:fs');
const pkg = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
if (pkg.version !== process.argv[3]) {
  console.error(`DSH 版本不符: ${pkg.version} != ${process.argv[3]}`);
  process.exit(1);
}
NODE

# 3. Repair the single official `web` profile. Its user patch (providers,
#    models, UI settings) is preserved; missing bundles and the generated
#    managed overlay are added.
say "配置 web profile"
mkdir -p -- "$PROFILE_DIR"
node - "$PROFILE_DIR/package.json" <<'NODE'
const fs = require('node:fs');
const file = process.argv[2];
const required = [
  '@deepseek-ai/dsh-base',
  '@deepseek-ai/dsh-web-app',
  '@deepseek-ai/dsh-acp-app',
  '@deepseek-ai/dsh-experimental-session-search',
];
let pkg = { name: 'dsh-profile-web', private: true, dependencies: {} };
if (fs.existsSync(file)) {
  pkg = JSON.parse(fs.readFileSync(file, 'utf8'));
  fs.copyFileSync(file, `${file}.bak-${Date.now()}`);
}
pkg.name ||= 'dsh-profile-web';
pkg.private = true;
pkg.dependencies ||= {};
pkg.dsh ||= {};
pkg.dsh.profile ||= {};
pkg.dsh.profile.bundles ||= [];
for (const bundle of required) {
  if (!pkg.dsh.profile.bundles.includes(bundle)) pkg.dsh.profile.bundles.push(bundle);
}
fs.writeFileSync(file, `${JSON.stringify(pkg, null, 2)}\n`, { mode: 0o600 });
NODE

[[ -f "$PROFILE_DIR/cordis.yml" ]] || printf '[]\n' > "$PROFILE_DIR/cordis.yml"
[[ -f "$PROFILE_DIR/pnpm-workspace.yaml" ]] || cat > "$PROFILE_DIR/pnpm-workspace.yaml" <<'YAML'
packages:
  - .

nodeLinker: hoisted
autoInstallPeers: false
YAML
if [[ ! -f "$PROFILE_DIR/cordis.patch.yml" ]]; then
  printf '# User profile patch. The Web UI writes providers, models and UI settings here.\n[]\n' \
    > "$PROFILE_DIR/cordis.patch.yml"
fi
chmod 600 "$PROFILE_DIR/cordis.yml" "$PROFILE_DIR/cordis.patch.yml" "$PROFILE_DIR/pnpm-workspace.yaml" 2>/dev/null || true

# The managed overlay is regenerated on every deploy. It holds deployment facts
# (port, OSBI MCP command, permission posture, ACP route, steer sidecar), not
# user provider/model settings.
node - "$OVERLAY" "$OSBI_MCP" "$PORT" "$TARGET/steer-plugin/index.js" "$HOME/.dsh-feishu/steer.sock" <<'NODE'
const fs = require('node:fs');
const [file, mcp, port, steerPlugin, steerSocket] = process.argv.slice(2);
const text = `# Generated by osbi-net deploy-dsh-feishu.sh. Do not edit by hand.
- id: webserver
  config:
    host: 127.0.0.1
    port: ${Number(port)}

- id: web-runtime
  config:
    openBrowser: false
    printUrl: true

- id: permission
  config:
    presets:
      read-only:
        sandbox: read-only
        approval: ask
      workspace-write:
        sandbox: workspace-write
        approval: ask
      danger-full-access:
        sandbox: danger-full-access
        approval: never
    defaultPreset: danger-full-access

- id: approval
  config:
    policy: never

# ACP sessions use the same live DSH default-model row as the Web UI. The
# expression is resolved when the process starts; restart after changing it.
- id: acp
  inject: [acpAppStartup, agentDefaultModel]
  config:
    provider: !!js "ctx.agentDefaultModel.currentSelection().provider"
    model: !!js "ctx.agentDefaultModel.currentSelection().model"

- insert:
    - id: osbi-local
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: osbi
        transport: stdio
        command: ${JSON.stringify(mcp)}
        args: []
        toolCallTimeoutMs: 90000
        failOnStartupError: false

    - id: feishu-steer
      name: ${JSON.stringify(steerPlugin)}
      config:
        socketPath: ${JSON.stringify(steerSocket)}
`;
fs.writeFileSync(file, text, { mode: 0o600 });
NODE

# 4. Fetch/copy the bridge, install dependencies and run offline tests.
say "安装 bridge"
mkdir -p -- "$TARGET"
SRC_REAL="$(realpath -- "$SRC")"
TARGET_REAL="$(realpath -m -- "$TARGET")"
if [[ "$SRC_REAL" != "$TARGET_REAL" ]]; then
  (cd -- "$SRC" && tar -cf - --exclude=.git --exclude=node_modules .) \
    | (cd -- "$TARGET" && tar -xf -)
fi
# Remove files that belonged to the old two-profile installer.
rm -f -- "$TARGET/deploy.sh" "$TARGET/deploy.test.mjs" "$TARGET/setup-service.mjs" \
  "$TARGET/acp.patch.yml" "$TARGET/steer.patch.yml" "$TARGET/smoke-steer.mjs" \
  "$TARGET/smoke3-perm.mjs"
(cd -- "$TARGET" && npm ci --no-audit --no-fund --registry="$NPM_REGISTRY")
(cd -- "$TARGET" && npm test)

# 5. Config: create a template only when absent; never overwrite Feishu secrets
#    or user edits. The bridge itself exits until the template is filled, so a
#    placeholder config does not start the unit.
say "检查飞书配置"
mkdir -p -- "$(dirname -- "$CONFIG")"
chmod 700 "$(dirname -- "$CONFIG")" 2>/dev/null || true
if [[ ! -f "$CONFIG" ]]; then
  node - "$CONFIG" "$HOME" <<'NODE'
const fs = require('node:fs');
const path = require('node:path');
const [file, home] = process.argv.slice(2);
const dir = path.dirname(file);
const secret = path.join(dir, 'app-secret');
fs.mkdirSync(dir, { recursive: true, mode: 0o700 });
if (!fs.existsSync(secret)) fs.writeFileSync(secret, '', { mode: 0o600 });
fs.mkdirSync(path.join(home, 'workspace'), { recursive: true, mode: 0o700 });
fs.writeFileSync(file, `${JSON.stringify({
  projects: {
    main: {
      cwd: path.join(home, 'workspace'),
      feishu: { appId: '', appSecretPath: secret },
    },
  },
  allowedChats: [],
  disabledGroupChats: [],
  groupRequireMention: true,
}, null, 2)}\n`, { mode: 0o600 });
console.log(`已生成配置模板 ${file}（填写 AppID 和 app-secret 后再启动服务）`);
NODE
fi

# The old bridge stored acp/webPatch/patch overrides in config.json. The
# single-profile bridge owns those launch details now; pin dshBin and drop the
# stale keys so they cannot override the generated profile.
node - "$CONFIG" "$DSH_BIN" <<'NODE'
const fs = require('node:fs');
const [file, dshBin] = process.argv.slice(2);
const config = JSON.parse(fs.readFileSync(file, 'utf8'));
let changed = false;
if (config.dshBin !== dshBin) { config.dshBin = dshBin; changed = true; }
for (const key of ['dshArgs', 'webPatch', 'patch', 'steerPatch']) {
  if (key in config) { delete config[key]; changed = true; }
}
if (changed) {
  fs.copyFileSync(file, `${file}.bak-${Date.now()}`);
  fs.writeFileSync(file, `${JSON.stringify(config, null, 2)}\n`, { mode: 0o600 });
  console.log(`已迁移旧启动配置 ${file}（dshBin 已指向固定运行时）`);
}
NODE

READY=0
if node - "$CONFIG" <<'NODE'

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const expand = (value) => String(value || '').replace(/^~(?=$|\/)/, os.homedir());
const config = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const projects = Object.values(config.projects || {});
if (projects.length === 0) process.exit(1);
for (const project of projects) {
  const feishu = project.feishu || {};
  const appId = String(feishu.appId || '').trim();
  const secret = expand(feishu.appSecretPath);
  const cwd = expand(project.cwd || os.homedir());
  if (!appId || ['cli_xxx', 'cli_yyy'].includes(appId)) process.exit(1);
  if (!secret || !fs.existsSync(secret)) process.exit(1);
  const secretStat = fs.statSync(secret);
  if (!secretStat.isFile() || secretStat.size === 0) process.exit(1);
  if (!fs.existsSync(cwd)) process.exit(1);
}
process.exit(0);
NODE
then READY=1; fi

# Port preflight: the old bridge has been stopped; anything else (usually
# osbi-dsh) must release 3080 before the combined process can bind it.
if command -v ss >/dev/null 2>&1 && ss -ltn 2>/dev/null | awk '{print $4}' | grep -q ":$PORT$"; then
  die "端口 $PORT 仍被占用；先停止 osbi-dsh.service（或改 DSH_FEISHU_PORT）"
fi

# 6. One user unit. The bridge is the parent process; the single dsh child
#    serves both transports.
say "写入用户服务"
mkdir -p -- "$UNIT_DIR"
NODE_BIN="$(command -v node)"
NODE_DIR="$(dirname -- "$NODE_BIN")"
sd_escape() {
  local v="${1//\\/\\\\}"
  v="${v//\"/\\\"}"
  v="${v//%/%%}"
  printf '%s' "$v"
}
sd_quote() { printf '"%s"' "$(sd_escape "$1")"; }
env_line() { printf 'Environment="%s=%s"\n' "$1" "$(sd_escape "$2")"; }

{
  printf '%s\n' \
    '# Generated by osbi-net deploy-dsh-feishu.sh.' \
    '[Unit]' \
    'Description=DeepSeek Harness web profile (Web + Feishu)' \
    'After=network-online.target osbi-client.service' \
    'Wants=network-online.target osbi-client.service' \
    ''
  printf '%s\n' '[Service]' 'Type=simple'
  printf 'WorkingDirectory=%s\n' "$(sd_escape "$TARGET")"
  env_line HOME "$HOME"
  env_line DSH_HOME "$DSH_HOME"
  env_line DSH_BIN "$DSH_BIN"
  env_line DSH_INSTALL_DIR "$DSH_INSTALL_DIR"
  env_line FEISHU_DSH_CONFIG "$CONFIG"
  env_line FEISHU_DSH_LOG_DIR "$LOG_DIR"
  env_line PATH "$NODE_DIR:$PROJECT_ROOT/.venv/bin:/usr/local/bin:/usr/bin:/bin"
  printf 'ExecStartPre=/bin/mkdir -p %s\n' "$(sd_quote "$LOG_DIR")"
  printf 'ExecStart=%s %s\n' "$(sd_quote "$NODE_BIN")" "$(sd_quote "$TARGET/feishu-dsh-bridge.mjs")"
  printf '%s\n' \
    'Restart=always' \
    'RestartSec=5' \
    'TimeoutStopSec=60' \
    'KillMode=control-group' \
    'UMask=0077' \
    'StandardOutput=journal' \
    'StandardError=journal' \
    ''
  printf '%s\n' '[Install]' 'WantedBy=default.target'
} > "$UNIT_DIR/$SERVICE"
chmod 600 "$UNIT_DIR/$SERVICE"

systemctl --user daemon-reload

if [[ "$READY" == 1 ]]; then
  say "启动 $SERVICE"
  systemctl --user enable "$SERVICE"
  systemctl --user restart "$SERVICE"
  sleep 2
  if ! systemctl --user is-active --quiet "$SERVICE"; then
    journalctl --user -u "$SERVICE" -n 30 --no-pager || true
    die "$SERVICE 启动失败"
  fi
  if ! loginctl enable-linger "$(id -un)" >/dev/null 2>&1; then
    echo "提示: 退出登录后要保持运行，请执行 sudo loginctl enable-linger $(id -un)"
  fi
else
  say "配置尚未完成，服务只写入未启用"
  cat <<EOF
请编辑 $CONFIG，填写 projects.<alias>.feishu.appId，并把 AppSecret 写入
projects.<alias>.feishu.appSecretPath 指向的文件（一行、权限 600），然后：

  systemctl --user enable --now $SERVICE
  systemctl --user status $SERVICE --no-pager
EOF
fi

cat <<EOF

完成。Web UI: http://127.0.0.1:$PORT
  取带 token 的地址: journalctl --user -u $SERVICE | grep '\[web\]'
  或 bridge 日志:    tail -f $LOG_DIR/bridge.log | grep '\[web\]'
飞书: systemctl --user status $SERVICE --no-pager
日志: journalctl --user -u $SERVICE -f
模型: 在 Web UI 添加 provider/默认模型后重启 $SERVICE；飞书新会话用 /model 查看，
      已有会话用 /model 切换或 /new 重开。
EOF
