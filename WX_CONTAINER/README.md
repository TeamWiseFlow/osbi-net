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
includes the WeChat 4.1.1.8 client. Get the public repository through the domestic
AtomGit mirror, or use an existing OSBI-Net checkout:

```bash
git clone --branch dev https://atomgit.com/wiseflow/osbi-net.git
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
`config.toml`; WeChat data is stored in the `osbi-wx_wechat-data` named volume.
This deployment does not automatically migrate another container's data volume.

```bash
docker compose logs -f wechat
docker compose restart wechat
docker compose up -d
docker compose down
```

Use `restart` after editing configuration. `up -d` checks the authorized image
reference for updates and recreates the container when it changes. Keep `.env`,
`config.toml` and the data volume during upgrades. `down` preserves the named
volume. The OSBI client and this container run separately; install the client
with the [client deployment guide](../client/README.md).
