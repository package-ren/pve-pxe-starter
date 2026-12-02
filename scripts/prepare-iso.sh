#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 4 ]; then
  echo "用法: $0 SOURCE_ISO OUTPUT_ISO ANSWER_URL FIRST_BOOT_SCRIPT" >&2
  exit 2
fi

source_iso="$1"
output_iso="$2"
answer_url="$3"
first_boot_script="$4"

proxmox-auto-install-assistant prepare-iso \
  --fetch-from http \
  "$source_iso" \
  --output "$output_iso" \
  --url "$answer_url" \
  --on-first-boot "$first_boot_script"

echo "已生成 $output_iso"

