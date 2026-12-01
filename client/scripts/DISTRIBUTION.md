# Ubuntu amd64 Tarball Distribution

`client/install.sh` and `client/install-atomgit.sh` are standalone Bash entry
points. They share the same implementation except for the route constant. The
bootstrap requires Ubuntu 22.04+ amd64, curl, GNU tar, gzip, SHA-256 tools and a
working systemd user session. Ubuntu derivatives must advertise `ubuntu` in
`ID_LIKE` and provide an Ubuntu codename. Run as the desktop user; sudo is used
only for missing OS libraries and, if needed, enabling user lingering.

## Artifact Contents

`osbi-client-<tag>-ubuntu-amd64.tar.gz` contains:

| Included in the tarball | Prepared on the customer's machine |
| --- | --- |
| Checksum-verified portable Node, including npm | No system Node installation |
| Pinned CPython standalone archive | Extract base and create venv at final path |
| Client-only wheel, including contracts, hunters, dashboard and MCP | Install wheel and client Python dependencies with `requirements.lock` constraints |
| Compiled browser JavaScript, bridge, scripts and npm lockfile | `npm ci --omit=dev --ignore-scripts` |
| Verified pinned GeoIP database and original signed UBO XPI | Download/verify Camoufox and its fingerprint model |
| Pinned `dsh-feishu` source, SDK lockfile and MIT license | Install bridge npm dependencies |
| DSH npm manifest/lockfile (no DSH host packages) | `npm ci` installs pinned DSH and its native runtime |
| Two skills and installation helpers | Create both user units, then copy skills to `~/.dsh/skills` |
| `build-info.json` with client/bridge revisions and DSH pin, licenses/notices | Start `osbi-client.service` and `dsh-feishu.service` |

No runner venv, node_modules, browser profiles, credentials, user configuration,
server packages, DSH host packages or model service are shipped. A venv is deliberately created at
its final path because its script shebangs are absolute. Only Camoufox is needed
by the acquisition backend; no additional Chromium installation is required.

The split follows `wiseflow`: runtime archives and fixed browser data ship in
the artifact; package dependencies and the large browser/model install at the
destination. This is an online installer, not a fully offline bundle.

## Build and Publish

The GitHub Action `.github/workflows/build-client-dist.yml` builds on Ubuntu
22.04 amd64 from the selected branch or tag. It uses nodejs.org, the official
python-build-standalone GitHub repository, npmjs.org, pypi.org and the browser
lock's original upstream URLs. Runtime and browser data hashes are checked.
Native Python client dependencies therefore remain compatible with the oldest
supported Ubuntu release. Local builds use the same script:

```bash
bash client/scripts/build-dist.sh v0.1.0 /absolute/output/directory
```

For a test build, dispatch **Build Client Tarball**, select the source branch
and enter a version label such as `v0.1.0-ci.1`. The label names the archive;
it does not require or create a Git tag. For example:

```bash
gh workflow run build-client-dist.yml --ref dev -f tag=v0.1.0-ci.1
```

Manual runs upload the archive and its `.sha256` sidecar as an Actions artifact
retained for 14 days. They do not create or update a GitHub release. Pushing a
test tag containing `-ci.`, such as `v0.1.0-ci.1`, also builds an artifact without
publishing a release; this works before the workflow reaches the default branch.
Other `v*` tags build that tag and attach both files to its GitHub release, with
the same Actions artifact retained. Creating a release is a separate operation,
not a side effect of developing the installer. The workflow must be present on
the repository's default branch before GitHub accepts manual dispatch.

The AtomGit code mirror is `https://atomgit.com/wiseflow/osbi-net`. Synchronize
the same tag, create its release in AtomGit and upload the **unchanged archive and
checksum sidecar from GitHub**. Code mirroring alone does not publish release
attachments. The installer uses AtomGit's v5 latest-release API and public
`releases/download/<tag>/<filename>` URLs, following the WiseFlow installer.
Until attachments are present, the domestic installer fails rather than
switching to GitHub. No AtomGit write credentials are needed on client machines.

The bridge comes from [TeamWiseFlow/codes](https://github.com/TeamWiseFlow/codes/tree/main/dsh-feishu),
fixed at `394fb735b6539399c5c9b4dcfc05832bfb77e6e0`. The build verifies the upstream
archive digest and copies only `dsh-feishu` and its MIT license. It adds a separate
SDK cache per bot to prevent cross-bot message de-duplication. User paths are
provided by the service adapter rather than the upstream workstation defaults.
The standalone DSH release is `0.2.2-rc.5`, with npm integrity hashes and transitive
versions in `deepseek-harness/package-lock.json`. Update the runtime pin and npm
manifest/lockfile together when upgrading DSH.

## Download Routes and Proxies

| Resource | Standard | AtomGit domestic |
| --- | --- | --- |
| Release metadata and tarball | GitHub | AtomGit API and release CDN |
| Node and Python runtime | Already bundled | Already bundled |
| Browser, DSH and Feishu npm packages | registry.npmjs.org | registry.npmmirror.com |
| Python packages | pypi.org | mirrors.aliyun.com/pypi/simple/ |
| Missing Ubuntu libraries | archive.ubuntu.com | mirrors.aliyun.com/ubuntu |
| GeoIP and UBO | Already bundled | Already bundled |
| Camoufox and fingerprint model | Official GitHub repositories | GitHub through `OSBI_GITHUB_PROXY`, default `https://ghfast.top` |

The GitHub prefix uses the same `PREFIX/https://github.com/...` format as
WiseFlow. `--github-proxy HTTPS_PREFIX` replaces it; SHA-256 pins remain in force.
`--proxy URL` sets HTTP/HTTPS transport proxy variables for curl, npm, pip, apt
and the managed Node installer (`NODE_USE_ENV_PROXY=1`). Standard proxy environment
variables also work. Proxy settings apply only during installation and are not
written to the service or shell profile. The bootstrap's initial curl command
must be given its own proxy setting when needed. Temporary apt source lists
select the requested route without rewriting the host's package sources.

`--tag vVERSION` / `OSBI_TAG` selects a release. `--root PATH` / `OSBI_HOME` selects
the program root. For a pre-downloaded tarball, set `OSBI_TARBALL` to its path,
place its `.sha256` sidecar next to it, and specify `--tag`. Python/npm packages
and browser/model downloads are still needed unless cached.

## Service, State and Upgrades

The default layout is `~/osbi-client/releases/<tag>-<unique-id>` with a `current`
symlink. The backend unit executes `current/.venv/bin/osbi-client serve` directly. It pins
the matching Node, browser package and asset directory; no shell startup script
is used. `Restart=on-failure`, cgroup shutdown and a private umask apply to the
whole backend process tree. Logs go to the user journal.

`dsh-feishu.service` runs the managed Node service adapter, which waits locally
for valid bot/model settings and then loads the bundled bridge. The bridge starts
DSH ACP children on demand and adds the OSBI MCP overlay; there is no third DSH
service. Its process tree is also stopped by systemd. The Feishu unit is created
before the two DSH skills are copied. Fresh installs create a private template at
`~/.dsh-feishu/config.json`; existing bot configuration, secrets and chat bindings
are preserved. Logs also appear in `~/.dsh-feishu/logs/bridge.log`.

Set the bot App ID and secret-file path in that config, then configure the DSH
provider, credentials and default model using the installed Web profile launcher
shown in the client manual. The Web process is only needed for configuration and
can be closed afterwards. The two user services remain resident.

Both units are enabled for `default.target`. User lingering keeps it running after
logout and starts it at boot. The current desktop environment is imported into
the user manager; boot startup waits up to 30 seconds for display variables.
Headless operation can continue without them. Visible verification needs an
active desktop; after a later desktop login, import display variables and restart
the service if necessary, as described in the client manual.

Re-running either bootstrap prepares a new release before stopping the old
services. It then switches `current`, reloads and restarts both units. Immediate
startup failure restores the previous symlink and both units. Later failures appear
in `systemctl --user status` and the journal; the installer cannot roll back
future data migrations. State stays in `~/.osbi/client` and browser assets in
`~/.osbi-browser`. Only the two named DSH skills are copied; other skills and all
DSH host profiles remain untouched by the installer. The DSH runtime itself uses
the existing `~/.dsh` when explicitly launched or started by the configured bridge.

The installer preserves `service.env` in the program root and existing systemd
drop-ins for both services. Put persistent environment overrides there, then restart the service.
Use `--wechat-container NAME` for an explicit WeChat container, or set
`WECHAT_LINUX_CONTAINER_CONTAINER` in `service.env`. No container is installed.
Old program releases are retained; remove an unused release only when no process
or `current` symlink refers to it. If interrupted, verify no installer is running
before removing the empty `.install.lock` directory.
