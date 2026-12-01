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

## Ubuntu tarball installation

The [quick installer](../../README.md#quick-install-ubuntu-amd64) installs the
locked DSH release from npm and the bundled Codes Feishu bridge. It creates
`osbi-client.service` and `dsh-feishu.service` before copying the two skills into
`~/.dsh/skills`, and enables/starts both units. The bridge runs DSH ACP children
on demand. DSH is not included in the tarball and has no third user service.

For the default installation, `bash ~/osbi-client/current/client/scripts/deepseek-harness/run.sh`
opens the managed DSH Web profile for model setup. The bridge shares `~/.dsh`
credentials and model settings and applies the OSBI MCP overlay automatically.
Feishu bot configuration, secrets and chat bindings stay in `~/.dsh-feishu`;
missing bot/model settings leave its service waiting locally.
