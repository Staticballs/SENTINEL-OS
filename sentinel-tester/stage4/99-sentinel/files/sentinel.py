"""SENTINEL OS • local system status. Standard library only; no privileged actions."""
import argparse
import html
import json
import os
import platform
import socket
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from string import Template

VERSION = "0.3.0"
GIB = 1024 ** 3
WEB = Path(__file__).resolve().parent / "web"


def read(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip("\0\n ")
    except (AttributeError, OSError):
        return ""


def number(s, scale=1):
    try:
        return round(float(s) / scale, 1)
    except (ValueError, TypeError):
        return None


def memory(info):
    try:
        values = {r.split(":")[0]: int(r.split()[1]) for r in info.splitlines()
                  if r.startswith(("MemTotal:", "MemAvailable:"))}
        total = values["MemTotal"]
        available = values["MemAvailable"]
        if not 0 <= available <= total or not total:
            return None, None
        return round((total - available) / 1024, 1), round(total / 1024, 1)
    except (ValueError, KeyError, IndexError):
        return None, None


def snapshot():
    used, total = memory(read("/proc/meminfo"))
    try:
        fs = os.statvfs("/")
        disk_used = round((fs.f_blocks - fs.f_bfree) * fs.f_frsize / GIB, 2)
        disk_size = round(fs.f_blocks * fs.f_frsize / GIB, 2)
    except (AttributeError, OSError):
        disk_used = disk_size = None
    try:
        load = round(os.getloadavg()[0], 2)
    except (AttributeError, OSError):
        load = None
    uptime = number(read("/proc/uptime").partition(" ")[0])
    return dict(
        version=VERSION, timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        hostname=socket.gethostname(), model=read("/proc/device-tree/model") or "Development host",
        architecture=platform.machine(), kernel=platform.release(), cores=os.cpu_count(),
        uptime_s=int(uptime) if uptime is not None else None, load_1m=load,
        memory_used_mib=used, memory_total_mib=total,
        root_used_gib=disk_used, root_total_gib=disk_size,
        temperature_c=number(read("/sys/class/thermal/thermal_zone0/temp"), 1000),
        preview=not Path("/etc/sentinel-release").is_file(),
    )


def fmt(v, unit=""):
    return "Unavailable" if v is None else f"{v}{unit}"


def duration(sec):
    if sec is None:
        return "Unavailable"
    d, rest = divmod(sec, 86400)
    h, rest = divmod(rest, 3600)
    return f"{d}d {h:02}h {rest // 60:02}m"


def view(s):
    v = dict(s, uptime=duration(s["uptime_s"]),
             mode="Local preview" if s["preview"] else "Tester edition",
             time=s["timestamp"][11:19] + " UTC")
    for kind, unit in (("memory", "MiB"), ("root", "GiB")):
        used, total = s[kind + "_used_" + unit.lower()], s[kind + "_total_" + unit.lower()]
        valid = used is not None and total
        v[kind + "_pct"] = f"{100*used/total:.0f}%" if valid else "—"
        v[kind + "_desc"] = f"{used:g} / {total:g} {unit}" if valid else "Unavailable"
        v[kind + "_bar"] = min(100, max(0, round(100*used/total))) if valid else 0
    return {k: fmt(val) for k, val in v.items()}


def report(s):
    v = view(s)
    return (f"SENTINEL OS  {VERSION}  /  {v['mode']}\n"
            f"Host       {v['hostname']}  •  {v['model']}\n"
            f"System     {v['architecture']}  •  {v['kernel']}\n"
            f"Uptime     {v['uptime']}\n"
            f"Load (1m)  {v['load_1m']}  /  {v['cores']} logical CPUs\n"
            f"Memory     {v['memory_desc']}\n"
            f"Root (/)   {v['root_desc']}\n"
            f"Thermal    {fmt(s['temperature_c'], ' °C')}\n"
            f"Sample     {v['timestamp']}")


def render(s):
    escaped = {key: html.escape(str(val), quote=True) for key, val in view(s).items()}
    return Template((WEB / "index.html").read_text(encoding="utf-8")).substitute(escaped)


class Status(BaseHTTPRequestHandler):
    server_version = "Sentinel/" + VERSION
    sys_version = ""

    def setup(self):
        self.request.settimeout(4)
        super().setup()

    def log_message(self, *args):
        pass  # Avoid logging client paths and query strings.

    def reply(self, code, mime, body):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_GET(self):
        port = self.server.server_port
        if self.headers.get_all("Host") not in ([f"127.0.0.1:{port}"], [f"localhost:{port}"]):
            return self.reply(403, "text/plain", "Use localhost on the configured port.\n")
        if self.path == "/":
            return self.reply(200, "text/html", render(snapshot()))
        if self.path == "/style.css":
            return self.reply(200, "text/css", (WEB / "style.css").read_text(encoding="utf-8"))
        if self.path == "/api/status":
            return self.reply(200, "application/json", json.dumps(snapshot(), allow_nan=False))
        if self.path == "/healthz":
            return self.reply(200, "text/plain", "ok\n")
        self.reply(404, "text/plain", "Not found\n")

    do_HEAD = do_GET


class LocalServer(HTTPServer):
    def __init__(self, port):
        super().__init__(("127.0.0.1", port), Status)


def main():
    parser = argparse.ArgumentParser(prog="sentinelctl", description="SENTINEL OS • read-only system monitor",
        epilog="Remote dashboard: ssh -N -L 127.0.0.1:8787:127.0.0.1:8787 USER@PI_IP (enable SSH first)")
    parser.add_argument("--version", action="version", version="SENTINEL OS " + VERSION)
    subs = parser.add_subparsers(dest="action", required=True)
    command = subs.add_parser("status", help="show current system measurements")
    command.add_argument("--json", action="store_true")
    subs.add_parser("dashboard", help="print dashboard address and access instructions")
    serve = subs.add_parser("serve", help="start a foreground, loopback-only dashboard")
    serve.add_argument("--port", default=8787, type=int)
    args = parser.parse_args()
    if args.action == "status":
        s = snapshot()
        print(json.dumps(s, indent=2, allow_nan=False) if args.json else report(s))
    elif args.action == "dashboard":
        print("Local: http://127.0.0.1:8787/\nRemote: first enable SSH, then on your PC:")
        print("ssh -N -L 127.0.0.1:8787:127.0.0.1:8787 USER@PI_IP")
    else:
        if not 1024 <= args.port <= 65535:
            parser.error("Use port 1024–65535")
        try:
            with LocalServer(args.port) as server:
                print(f"SENTINEL OS • http://127.0.0.1:{args.port}/", flush=True)
                server.serve_forever()
        except KeyboardInterrupt:
            pass
        except OSError as exc:
            sys.exit(f"Dashboard unavailable: {exc}")


if __name__ == "__main__":
    main()
