#!/usr/bin/env python3
"""Сервіси роутера RTR (192.168.1.1): веб-інтерфейс з Basic-автентифікацією (порт 80) і FTP (порт 21).
Запуск у netns rtr: sudo ip netns exec rtr python3 router_server.py"""
import base64
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pyftpdlib.authorizers import DummyAuthorizer
from pyftpdlib.handlers import FTPHandler
from pyftpdlib.servers import FTPServer

WEB_USER, WEB_PASS = "admin", "admin"
FTP_USER, FTP_PASS = "student", "qa2026"
FTP_ROOT = Path("/tmp/rtr_ftp")

PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Router 192.168.1.1</title></head>
<body><h1>Router 192.168.1.1</h1><h2>Status</h2>
<table border="1" cellpadding="4">
<tr><td>LAN IP</td><td>192.168.1.1 / 255.255.255.0</td></tr>
<tr><td>Firmware</td><td>QA-Lab 1.0</td></tr>
<tr><td>Uptime</td><td>{uptime}</td></tr>
</table></body></html>
"""


class Web(BaseHTTPRequestHandler):
    server_version = "RouterWeb/1.0"

    def do_GET(self):
        token = base64.b64encode(f"{WEB_USER}:{WEB_PASS}".encode()).decode()
        if self.headers.get("Authorization") != f"Basic {token}":
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="Router"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path not in ("/", "/index.html"):
            self.send_error(404)
            return
        uptime = Path("/proc/uptime").read_text().split()[0]
        body = PAGE.format(uptime=f"{float(uptime):.0f} s").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    FTP_ROOT.mkdir(exist_ok=True)
    (FTP_ROOT / "config_backup.txt").write_text("hostname router\nlan 192.168.1.1/24\n" * 40)
    web = ThreadingHTTPServer(("0.0.0.0", 80), Web)
    threading.Thread(target=web.serve_forever, daemon=True).start()

    auth = DummyAuthorizer()
    auth.add_user(FTP_USER, FTP_PASS, str(FTP_ROOT), perm="elr")
    FTPHandler.authorizer = auth
    FTPHandler.passive_ports = range(50000, 50010)
    FTPHandler.banner = "Router FTP ready"
    print("HTTP :80, FTP :21 на 192.168.1.1", flush=True)
    FTPServer(("0.0.0.0", 21), FTPHandler).serve_forever()


if __name__ == "__main__":
    main()
