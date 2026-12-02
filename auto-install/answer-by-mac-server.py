#!/usr/bin/env python3
import argparse
import json
import mimetypes
import os
import posixpath
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

MAC_RE = re.compile(r"(?i)\b[0-9a-f]{2}(?::[0-9a-f]{2}){5}\b")


def normalize_mac(mac):
    return mac.lower()


def find_macs(value):
    found = set()
    if isinstance(value, dict):
        for item in value.values():
            found.update(find_macs(item))
    elif isinstance(value, list):
        for item in value:
            found.update(find_macs(item))
    elif isinstance(value, str):
        found.update(normalize_mac(match.group(0)) for match in MAC_RE.finditer(value))
    return found


def toml_string(value):
    return json.dumps(str(value))


def toml_list(values):
    return "[" + ", ".join(toml_string(v) for v in values) + "]"


def render_answer(host, defaults):
    cfg = defaults.copy()
    cfg.update(host)

    lines = [
        "[global]",
        f"keyboard = {toml_string(cfg['keyboard'])}",
        f"country = {toml_string(cfg['country'])}",
        f"fqdn = {toml_string(cfg['fqdn'])}",
        f"mailto = {toml_string(cfg['mailto'])}",
        f"timezone = {toml_string(cfg['timezone'])}",
        f"root-password = {toml_string(cfg['root_password'])}",
        "reboot-on-error = false",
        "",
        "[network]",
        f"source = {toml_string(cfg.get('network_source', 'from-dhcp'))}",
    ]

    if cfg.get("network_source") == "from-answer":
        lines += [
            f"cidr = {toml_string(cfg['cidr'])}",
            f"gateway = {toml_string(cfg['gateway'])}",
            f"dns = {toml_string(cfg['dns'])}",
        ]

    lines += [
        "",
        "[disk-setup]",
        f"filesystem = {toml_string(cfg['filesystem'])}",
        f"disk-list = {toml_list(cfg['disk_list'])}",
        "",
        "[first-boot]",
        'source = "from-iso"',
        'ordering = "fully-up"',
        "",
    ]

    return "\n".join(lines)


class Handler(BaseHTTPRequestHandler):
    server_version = "pve-answer-server/0.1"

    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args))

    def send_text(self, status, text, content_type="text/plain; charset=utf-8"):
        data = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if self.path != "/answer":
            self.send_error(404)
            return

        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(body.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            payload = {}

        posted_macs = find_macs(payload)
        inventory = self.server.inventory
        hosts = {normalize_mac(k): v for k, v in inventory.get("hosts", {}).items()}
        matched = None
        for mac in sorted(posted_macs):
            if mac in hosts:
                matched = hosts[mac]
                print(f"matched {mac} -> {matched.get('fqdn', '<no-fqdn>')}")
                break

        if matched is None:
            self.send_text(404, "no matching host for posted MAC addresses\n")
            print(f"unmatched MACs: {sorted(posted_macs)}")
            return

        answer = render_answer(matched, inventory["defaults"])
        self.send_text(200, answer, "application/toml; charset=utf-8")

    def do_GET(self):
        return self.handle_file_request(send_body=True)

    def do_HEAD(self):
        return self.handle_file_request(send_body=False)

    def handle_file_request(self, send_body):
        if self.path == "/boot.ipxe":
            return self.serve_file(self.server.boot_ipxe, send_body=send_body)
        if self.path == "/first-boot.sh":
            return self.serve_file(self.server.first_boot, send_body=send_body)
        if self.path == "/proxmox-ve-auto.iso":
            return self.serve_file(self.server.iso, send_body=send_body)
        if self.path.startswith("/pxe-auto/"):
            return self.serve_static_file(
                self.server.pxe_dir, "/pxe-auto/", send_body=send_body
            )
        if self.path.startswith("/templates/"):
            return self.serve_static_file(
                self.server.templates_dir, "/templates/", send_body=send_body
            )
        self.send_error(404)

    def serve_static_file(self, root, prefix, send_body=True):
        rel = posixpath.normpath(self.path[len(prefix):]).lstrip("/")
        target = (root / rel).resolve()
        root = root.resolve()
        if root not in target.parents and target != root:
            self.send_error(403)
            return
        return self.serve_file(target, send_body=send_body)

    def serve_file(self, path, send_body=True):
        path = Path(path)
        if not path.is_file():
            self.send_error(404)
            return
        content_type = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(path.stat().st_size))
        self.end_headers()
        if not send_body:
            return
        with path.open("rb") as f:
            while True:
                chunk = f.read(1024 * 1024)
                if not chunk:
                    break
                self.wfile.write(chunk)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--listen", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--inventory", required=True)
    parser.add_argument("--templates-dir", default="templates")
    parser.add_argument("--first-boot", default="scripts/first-boot.sh")
    parser.add_argument("--boot-ipxe", default="pxe/boot.ipxe")
    parser.add_argument("--iso", default="proxmox-ve-auto.iso")
    parser.add_argument("--pxe-dir", default="pxe-auto")
    args = parser.parse_args()

    with open(args.inventory, "r", encoding="utf-8") as f:
        inventory = json.load(f)

    server = ThreadingHTTPServer((args.listen, args.port), Handler)
    server.inventory = inventory
    server.templates_dir = Path(args.templates_dir)
    server.first_boot = Path(args.first_boot)
    server.boot_ipxe = Path(args.boot_ipxe)
    server.iso = Path(args.iso)
    server.pxe_dir = Path(args.pxe_dir)

    print(f"serving on http://{args.listen}:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()

