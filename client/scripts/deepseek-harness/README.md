# DeepSeek Harness Integration

The first implementation provides management/query skills and a stdio MCP adapter
to the persistent local backend. Start the backend, install skills with
`client/scripts/deepseek-harness/install.py`, and use `client/scripts/deepseek-harness/run.sh` to launch the pinned host
with the included MCP overlay. Existing host profiles are preserved.
For a fresh machine, `bash client/scripts/install.sh --agent dsh` installs the
common backend/browser and these skills together. It does not download the DSH
host until the launcher is explicitly run. Other agent frameworks use the same
backend; only their skill paths, MCP registration and launch adapter differ.

See the [client guide](../../README.md) for layout and commands, and
[installation and operation](../../../docs/running.md) for deployment details.
Local selection tools prepare evidence for agent-written reports. The persistent
backend also generates and schedules TopNews/Weeklyreport, with delivery controlled
by each task's targets and dry-run setting. Read `osbi-manage` for configuration
and `osbi-query` for evidence and report preparation.

## One-profile deployment (Web UI + Feishu)

`deploy-dsh-feishu.sh` is the current deployment entry point. It replaces the
old `dsh-web.service` + `acp` profile layout with **one** official DSH `web`
profile and one `dsh-feishu.service`:

```sh
bash ~/osbi-net/client/scripts/deepseek-harness/deploy-dsh-feishu.sh
```

It stops/removes the existing `dsh-feishu.service`, installs DSH `0.2.2-rc.5`
under `~/.local/share/dsh-feishu/dsh` (skipped when already present), repairs
`~/.dsh/profiles/web` by adding `dsh-acp-app` while preserving its existing
providers/model/UI settings, writes the managed `dsh-feishu.patch.yml` (Web host,
unattended permission, ACP default-model route, OSBI MCP, steer sidecar, and the
`acp-standard-preset` row), and installs the Codes bridge from AtomGit `feat/dsh`
(or `--source <local-dir|git-url>`).

The managed overlay pins `agent-preset-registry.default: standard` and mounts
`standard-preset.mjs` for ACP root sessions. `dsh-web-app` moves bash/read/edit
behind Agent presets while `dsh-acp` creates sessions without one, so without
this row a fresh Feishu session would only see host-plane MCP/session tools.
The bridge also treats Feishu card failures and `230001` as a durable text
fallback: a fallback message is never updated as a card.

Requirements: Ubuntu x86_64, Node >= 24.9, npm, git, user `systemctl --user`,
and an installed OSBI MCP executable. It defaults to
`<project>/.venv/bin/osbi-mcp`; set `OSBI_MCP` to reuse a tarball venv after
binding it to current source as described in the
[client manual](../../README.md#reuse-a-tarball-runtime-with-current-source).
The MCP executable's directory is also added to the generated service's PATH.
The deployer searches
`<project>/.osbi/bin`, `<project>/tools/node/bin`, and
`${OSBI_HOME:-$HOME/osbi-client}/current/tools/node/bin` before the inherited
`PATH`. Node/npm prepared by the source installer or runtime helper therefore
remain discoverable in a fresh terminal. Deployment does not download Node or
edit shell profiles; the selected Node path is recorded in the generated user
service. Keep that runtime directory in place.

The Web UI listens on
`127.0.0.1:3080`; its tokenized URL is logged by the bridge (`[web]` lines in
`journalctl --user -u dsh-feishu.service`). Add a provider/default model in the
Web UI, restart the unit, then pick it in Feishu with `/model` (new sessions)
or `/new` (existing chats keep their recorded model).

npm packages are fetched from the Aliyun mirror `https://registry.npmmirror.com`
(override with `NPM_REGISTRY`). `--source`, `--target`, `--dsh-home` and `--ref`
override defaults. `DSH_RUNTIME` can point to an existing
`~/osbi-client/current/tools/dsh` installation; an exact DSH version match skips
installing the host again. Bridge dependencies still use `npm ci` through the
selected registry. `--dry-run` only prints paths and the plan; it does not
validate prerequisites. The script stops the bridge, so run it from a
terminal, not from the Feishu session it hosts.

Overlay regression test (no service changes):

```sh
cd client/scripts/deepseek-harness
npm test                      # renders --print-overlay and checks the standard-preset overlay
bash deploy-dsh-feishu.sh --print-overlay
```

## Ubuntu tarball installation

The next tarball includes the current client backend, pinned DSH host and native
runtime, plus the reviewed `dsh-feishu` source and production npm dependencies.
It creates and enables exactly two user services: `osbi-client.service` and
`dsh-feishu.service`. No extra bridge deployment command is needed.

The adapter uses the same single Web/ACP profile, OSBI MCP, standard preset and
steer overlay as `deploy-dsh-feishu.sh`. Bot configuration, secrets and chat
bindings stay in `~/.dsh-feishu`; missing bot credentials leave the service waiting
locally. Existing provider/model patches are preserved. For model setup, stop
`dsh-feishu.service`, run
`bash ~/osbi-client/current/client/scripts/deepseek-harness/run.sh`, save settings,
close the launcher and restart the service. This prevents a second Web process
from conflicting with the bridge's Web port.

These changes require a newly built release; existing tarballs retain the earlier
bridge layout. Development changes do not trigger a new build. Versioning and
publication are planned for the next `dev` → `master` release. To reuse a currently
published tarball's Python/Node/browser resources with newer source in the
meantime, follow [Reuse a tarball runtime with current source](../../README.md#reuse-a-tarball-runtime-with-current-source),
including its `OSBI_MCP` and `DSH_RUNTIME` overrides.
