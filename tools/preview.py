"""Render the actual Home interface with a fixed, fictional session. No probes."""
import datetime as dt
import sys
from pathlib import Path
import cairo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sentinel-tester/stage4/99-sentinel/files"))
import home as app

def render(output):
    now = dt.datetime(2026, 12, 31, 14, 32, 18)
    d = app.state()
    lan = [
        ("Media server", "192.0.2.18", "TCP", 32400),
        ("Workstation", "192.0.2.25", "Device", 0),
        ("Lab storage", "192.0.2.40", "TCP", 445),
    ]
    targets = lan + list(app.UPLINK)
    d.update(now=now, ip="192.0.2.10", page=6, online=True, checked=now,
             targets=targets, results={}, map_key=lan[0], alert_wait="")
    for i, (dev, result) in enumerate(zip(targets, ("Port open", "Replied", "Port open",
                                                      "Port open", "Resolved", "Resolved"), strict=True)):
        hits = [True] * 16
        if not i:
            hits[7] = False
        d["results"][dev] = dict(row=("Replied", result, (2, 1, 3, 18, 24, 4)[i], True),
                                 hits=hits, seen=now)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, app.W, app.H)
    app.draw(cairo.Context(surf), d, app.banner())
    surf.write_to_png(str(output))

if __name__ == "__main__":
    render(ROOT / "docs/assets/lab-map.png")
