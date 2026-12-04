#!/usr/bin/env bash
# Standalone release bootstrap. Keep both entry points identical except ROUTE.
set -euo pipefail
ROUTE=atomgit

download() {
  local url="$1"
  if [[ -n "${OSBI_GITHUB_PROXY:-}" ]]; then
    local prefix="${OSBI_GITHUB_PROXY%/}" pattern='^https://[[:alnum:].-]+(:[0-9]+)?(/[^?#[:space:]]*)?$'
    [[ "$prefix" =~ $pattern ]] || { echo 'OSBI_GITHUB_PROXY must be an HTTPS URL prefix without credentials, query or fragment.' >&2; return 1; }
    case "$url" in https://github.com/*|https://api.github.com/*) url="$prefix/$url" ;; esac
  fi
  curl --fail --location --proto '=https' --proto-redir '=https' --retry 3 \
    --connect-timeout 20 --speed-time 60 --speed-limit 1024 --output "$2" "$url"
}

main() (
  local root="${OSBI_HOME:-$HOME/osbi-client}" tag="${OSBI_TAG:-}" container="${WECHAT_LINUX_CONTAINER_CONTAINER:-}" value
  while (( $# )); do
    case "$1" in
      --root|--tag|--proxy|--github-proxy|--wechat-container)
        (( $# >= 2 )) && [[ -n "$2" ]] || { echo "Missing value for $1" >&2; exit 2; }
        value="$2"
        case "$1" in
          --root) root="$value" ;;
          --tag) tag="$value" ;;
          --proxy) export https_proxy="$value" http_proxy="$value" HTTPS_PROXY="$value" HTTP_PROXY="$value" ;;
          --github-proxy) export OSBI_GITHUB_PROXY="$value" ;;
          --wechat-container) container="$value" ;;
        esac
        shift 2 ;;
      --help|-h)
        printf '%s\n' 'Usage: bash install.sh [--root PATH] [--tag vVERSION] [--proxy URL]' \
          '       [--github-proxy HTTPS_PREFIX] [--wechat-container NAME|none]' \
          'Ubuntu 22.04+ amd64. Installs the release client backend, DSH and dsh-feishu.' \
          'Enables osbi-client.service and dsh-feishu.service (systemd --user), plus two DSH skills.' \
          'OSBI_TARBALL=/path/to/archive uses a local tarball and its .sha256 sidecar.'
        exit 0 ;;
      *) echo "Unknown option: $1" >&2; exit 2 ;;
    esac
  done
  [[ "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]] || { echo 'Only Ubuntu amd64 is supported.' >&2; exit 1; }
  source /etc/os-release
  if ! [[ "$ID" == ubuntu || " ${ID_LIKE:-} " == *' ubuntu '* ]] || (( ${VERSION_ID%%.*} < 22 )); then
    echo 'Ubuntu 22.04 or newer (including Ubuntu derivatives) is required.' >&2; exit 1
  fi
  [[ "$(id -u)" != 0 ]] || { echo 'Run as your desktop user, without sudo. apt uses sudo only when needed.' >&2; exit 1; }
  for value in curl tar gzip sha256sum systemctl; do
    command -v "$value" >/dev/null || { echo "Install the required command first: $value" >&2; exit 1; }
  done
  systemctl --user show-environment >/dev/null || { echo 'Run inside a login session with a systemd user manager.' >&2; exit 1; }
  if [[ "$ROUTE" == atomgit ]]; then
    export OSBI_GITHUB_PROXY="${OSBI_GITHUB_PROXY:-https://ghfast.top}"
    api=https://api.atomgit.com/api/v5/repos/wiseflow/osbi-net/releases/latest
    base=https://atomgit.com/wiseflow/osbi-net/releases/download
  else
    api=https://api.github.com/repos/TeamWiseFlow/osbi-net/releases/latest
    base=https://github.com/TeamWiseFlow/osbi-net/releases/download
  fi
  umask 077
  mkdir -p "$root"
  root="$(cd "$root" && pwd -P)"
  [[ "$root" != / && "$root" != "$HOME" && "$root" != *$'\n'* && "$root" != *$'\r'* && "$root" != *:* ]] || {
    echo 'Choose a dedicated program directory without newline or colon characters.' >&2; exit 2;
  }
  [[ ! -e "$root/current" || -L "$root/current" ]] || { echo 'The program root contains an unmanaged current directory.' >&2; exit 1; }
  mkdir "$root/.install.lock" 2>/dev/null || { echo "Another installation is running; inspect $root/.install.lock if interrupted." >&2; exit 1; }
  local temporary
  temporary="$(mktemp -d)"
  trap 'rm -rf "$temporary"; rmdir "$root/.install.lock"' EXIT
  if [[ -z "$tag" ]]; then
    download "$api" "$temporary/release.json"
    tag="$(sed -nE 's/.*"tag_name"[[:space:]]*:[[:space:]]*"([^" ]+)".*/\1/p' "$temporary/release.json" | head -n 1)"
  fi
  [[ "$tag" =~ ^v[0-9][A-Za-z0-9._-]*$ ]] || { echo 'Cannot resolve a release tag; specify --tag vVERSION.' >&2; exit 1; }
  local asset="osbi-client-${tag}-ubuntu-amd64.tar.gz" archive="$temporary/release.tar.gz" expected actual
  if [[ -n "${OSBI_TARBALL:-}" ]]; then
    cp "$OSBI_TARBALL" "$archive"
    cp "$OSBI_TARBALL.sha256" "$temporary/checksum"
  else
    download "$base/$tag/$asset.sha256" "$temporary/checksum"
    download "$base/$tag/$asset" "$archive"
  fi
  read -r expected _ < "$temporary/checksum"
  [[ "$expected" =~ ^[a-f0-9]{64}$ ]] || { echo 'Invalid release checksum.' >&2; exit 1; }
  actual="$(sha256sum "$archive")"
  [[ "${actual%% *}" == "$expected" ]] || { echo 'Release SHA-256 mismatch; installation stopped.' >&2; exit 1; }
  tar -tzf "$archive" > "$temporary/entries"
  if awk '/^\// || /(^|\/)\.\.(\/|$)/ {bad=1} END {exit !bad}' "$temporary/entries"; then
    echo 'Unsafe archive paths.' >&2; exit 1
  fi
  mkdir -p "$root/releases"
  local release
  release="$(mktemp -d "$root/releases/${tag}-XXXXXX")"
  tar -xzf "$archive" --no-same-owner -C "$release"
  [[ -f "$release/build-info.json" && -f "$release/client/scripts/install-dist.sh" ]] || { echo 'Incomplete client distribution.' >&2; exit 1; }
  bash "$release/client/scripts/install-dist.sh" "$root" "$ROUTE" "$container"
)

if [[ "${OSBI_INSTALL_NO_RUN:-0}" != 1 ]]; then main "$@"; fi
