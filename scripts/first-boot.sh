#!/usr/bin/env bash
set -euo pipefail

SERVER_URL="${PVE_BOOTSTRAP_URL:-http://192.168.50.10:8080}"
MANIFEST_URL="${PVE_TEMPLATE_MANIFEST_URL:-$SERVER_URL/templates/template-manifest.tsv}"
WORK_DIR="/var/tmp/pve-template-import"
MARKER="/var/lib/pve-template-import.done"

log() {
  echo "[pve-first-boot] $*"
}

if [ -f "$MARKER" ]; then
  log "already completed"
  exit 0
fi

mkdir -p "$WORK_DIR"

log "waiting for network"
for _ in $(seq 1 60); do
  if curl -fsS "$MANIFEST_URL" -o "$WORK_DIR/template-manifest.tsv"; then
    break
  fi
  sleep 5
done

if [ ! -s "$WORK_DIR/template-manifest.tsv" ]; then
  log "failed to fetch template manifest: $MANIFEST_URL"
  exit 1
fi

# 可选：配置 no-subscription 软件源。如果你们使用企业订阅源，请注释掉这一段。
if [ -f /etc/apt/sources.list.d/pve-enterprise.list ]; then
  sed -i 's/^deb /# deb /' /etc/apt/sources.list.d/pve-enterprise.list || true
fi
if [ -f /etc/debian_version ]; then
  codename="$(. /etc/os-release && echo "$VERSION_CODENAME")"
  echo "deb http://download.proxmox.com/debian/pve $codename pve-no-subscription" \
    > /etc/apt/sources.list.d/pve-no-subscription.list
fi

apt-get update || true

tail -n +2 "$WORK_DIR/template-manifest.tsv" | while IFS=$'\t' read -r type vmid name storage path; do
  [ -n "${type:-}" ] || continue
  [ -n "${vmid:-}" ] || continue
  [ -n "${path:-}" ] || continue

  file="$WORK_DIR/$(basename "$path")"
  url="$SERVER_URL/templates/$path"
  log "downloading $url"
  curl -fL "$url" -o "$file"

  if [ "$type" = "vm" ]; then
    if qm status "$vmid" >/dev/null 2>&1; then
      log "vm $vmid exists, skipping"
      continue
    fi
    log "restoring vm template $vmid $name"
    qmrestore "$file" "$vmid" --storage "$storage"
    qm set "$vmid" --name "$name"
    qm template "$vmid" || true
  elif [ "$type" = "ct" ]; then
    if pct status "$vmid" >/dev/null 2>&1; then
      log "ct $vmid exists, skipping"
      continue
    fi
    log "restoring ct template $vmid $name"
    pct restore "$vmid" "$file" --storage "$storage"
    pct set "$vmid" --hostname "$name"
    pct template "$vmid" || true
  else
    log "unknown template type: $type"
    exit 1
  fi
done

touch "$MARKER"
log "template import complete"

