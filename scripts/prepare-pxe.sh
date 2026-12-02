#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 4 ]; then
  echo "用法: $0 SOURCE_ISO OUTPUT_DIR ANSWER_URL FIRST_BOOT_SCRIPT" >&2
  exit 2
fi

source_iso="$1"
output_dir="$2"
answer_url="$3"
first_boot_script="$4"

mkdir -p "$output_dir"

proxmox-auto-install-assistant prepare-iso \
  "$source_iso" \
  --fetch-from http \
  --output "$output_dir" \
  --url "$answer_url" \
  --on-first-boot "$first_boot_script" \
  --pxe \
  --pxe-loader ipxe

echo "已生成 PXE 启动文件到 $output_dir"
