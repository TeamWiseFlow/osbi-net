# Optional WeChat container

This directory publishes deployment templates only. The WeChat module's
implementation source and container images are private and are not included in
OSBI-Net. Access is available by authorization to users who need information
acquisition from WeChat Official Accounts or WeChat groups.

Contact [zm.zhao@foxmail.com](mailto:zm.zhao@foxmail.com) to request access. The
approved image reference, Registry access and desktop login details are supplied
separately. Downloading these templates does not grant access to the private
image. The published files contain no Registry credentials, private keys, actual
API tokens, desktop passwords or customer configuration.

## Prepare

Use Linux amd64 with Docker Engine and Docker Compose. The approved image
includes the WeChat 4.1.1.8 client. Get the public repository or use an existing
OSBI-Net checkout that contains this directory:

```bash
git clone --branch dev https://github.com/TeamWiseFlow/osbi-net.git
cd osbi-net/WX_CONTAINER
cp .env.example .env
cp config.example.toml config.toml
```

Set `WX_CONTAINER_IMAGE` in `.env` to the full approved image reference. Set a
unique `api.token` in `config.toml`; optionally add contact or group display names
to `listen.auto`. Both local files are ignored by Git. Keep the Registry password
in Docker's credential storage rather than either file.

## Start

Log in to the Registry hostname from the approved image reference. The following
command obtains that hostname from the resolved Compose image:

```bash
wx_container_image=$(docker compose config --images) &&
  docker login "${wx_container_image%%/*}"
docker compose up -d
```

Use the same Docker user and context for login and Compose. Enter the authorized
Registry username and password when prompted. Compose pulls the private image;
no source checkout of the module, local build or WeChat installer is needed.

Open `http://localhost:6080/vnc.html`, use the desktop password supplied with
your authorization, and scan the WeChat login QR code. Ports 5901, 6080 and 8899
bind to host loopback. For a remote host, forward the required ports over SSH.

## Data and operation

The container is named `wechat-linux-container`, matching the OSBI client default.
The API is at `http://localhost:8899`; requests use
`Authorization: Bearer <your-api-token>`. Configuration is mounted from the local
`config.toml`. The `osbi-wx_wechat-data` volume preserves `.xwechat`, including
database keys, and `osbi-wx_wechat-documents` preserves `Documents`, including
account databases stored there. Both survive container recreation. This
deployment does not automatically migrate another container's data volumes.

After starting the container and logging in, the OSBI client automatically finds
the account database inside it. It scans all account directories under
`/home/wechat/Documents/xwechat_files` and the legacy
`/home/wechat/.local/share/weixin/data`, choosing the newest message directory
among accounts containing `db_storage/message/biz_message_0.db`. Normal deployment
does not require finding an account path or setting
`WECHAT_LINUX_CONTAINER_WX_USER_DIR`. That variable remains an optional client
backend override for a nonstandard layout or a specific account; set it to the
container path above `db_storage`. Remove an obsolete override to restore
automatic discovery.

```bash
docker compose logs -f wechat
docker compose restart wechat
docker compose up -d
docker compose down
```

Use `restart` after editing configuration. `up -d` checks the authorized image
reference for updates and recreates the container when it changes. Keep `.env`,
`config.toml` and both data volumes during upgrades. `down` preserves the named
volumes. The OSBI client and this container run separately; install the client
with the [client deployment guide](../client/README.md).
