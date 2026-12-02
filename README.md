# PVE PXE 批量自动安装方案

这套 starter kit 用来串起三件事：

1. 通过 PXE/iPXE 启动 `proxmox-auto-install-assistant` 生成的 PXE 安装文件。
2. 安装器通过 HTTP 获取 `answer.toml`，实现无人值守安装。
3. 系统首次启动后执行 `first-boot.sh`，自动导入你们的 VM/LXC 模板。

## 推荐流程

1. 在 Debian 或 Proxmox 辅助机上准备 PXE 自动安装文件。
2. 用 HTTP 服务发布 PXE 安装文件、iPXE 脚本、answer 接口、首启脚本和模板仓库。
3. 配置 DHCP/TFTP，让目标服务器 PXE 启动并链式加载 iPXE。
4. 目标服务器从 PXE 启动。
5. Proxmox 安装器把硬件信息 POST 到 answer 服务；服务按 MAC 返回该机器专属的 `answer.toml`。
6. PVE 安装完成并首次启动后，`first-boot.sh` 根据 `template-manifest.tsv` 导入模板。

## 文件说明

- `pxe/dnsmasq.conf.example`：DHCP/TFTP 示例配置。
- `pxe/boot.ipxe`：iPXE 入口脚本，链式加载 `pxe-auto/boot.ipxe`。
- `auto-install/answer.static.toml`：最小静态 answer 示例。
- `auto-install/inventory.json`：MAC 到主机配置的映射表，用于动态生成 answer。
- `auto-install/answer-by-mac-server.py`：轻量 HTTP answer/模板服务。
- `scripts/prepare-pxe.sh`：封装 `proxmox-auto-install-assistant` 的 PXE 准备脚本。
- `scripts/prepare-iso.sh`：保留给 BMC/虚拟光驱场景的自动安装 ISO 准备脚本。
- `scripts/first-boot.sh`：PVE 首启 hook，用于配置软件源并导入模板。
- `scripts/template-manifest.example.tsv`：模板导入清单示例。
- `详细操作步骤.md`：从零搭建到批量装机的完整中文 runbook。

## 准备 PXE 自动安装文件

在 Debian 或 Proxmox 辅助机上执行：

```bash
apt update
apt install -y proxmox-auto-install-assistant xorriso
cd /srv/pve-pxe

./scripts/prepare-pxe.sh \
  ./proxmox-ve.iso \
  ./pxe-auto \
  http://PXE_SERVER:8080/answer \
  ./scripts/first-boot.sh
```

正式批量装机前，先校验一份 answer 文件：

```bash
proxmox-auto-install-assistant validate-answer ./auto-install/answer.static.toml
```

## 启动 Answer 服务

```bash
cd /srv/pve-pxe
python3 auto-install/answer-by-mac-server.py \
  --listen 0.0.0.0 \
  --port 8080 \
  --inventory auto-install/inventory.json \
  --templates-dir templates \
  --first-boot scripts/first-boot.sh \
  --boot-ipxe pxe/boot.ipxe \
  --pxe-dir pxe-auto
```

常用接口：

- `POST /answer`：Proxmox 安装器获取 answer 的接口。
- `GET /boot.ipxe`：iPXE 入口脚本。
- `GET /pxe-auto/<file>`：PXE 自动安装文件。
- `GET /first-boot.sh`：首启 hook 脚本。
- `GET /templates/<file>`：模板仓库文件。

## 模板导入格式

把模板备份文件放到 `templates/` 目录，并发布一个清单：

```text
type    vmid    name            storage     path
vm     9000    debian12-base   local-lvm   vzdump-qemu-9000.vma.zst
ct     9100    ubuntu-base     local-lvm   vzdump-lxc-9100.tar.zst
```

首启脚本会用 `qmrestore` 恢复 VM 备份，用 `pct restore` 恢复 CT 备份，然后尽量把它们标记为模板。

## PXE 注意事项

PXE 启动仍然对 BIOS/UEFI 固件比较敏感。建议先用和生产环境同型号、同启动模式的服务器试跑一台。

如果 PXE 启动时卡在安装介质或 initrd 阶段，可以优先考虑两种替代方案：

1. 用 BMC/iDRAC/iLO 挂载已经注入 answer 的自动安装 ISO。
2. 改成 Debian netboot 自动安装 Debian，然后在首启流程里安装 Proxmox VE 软件包。

