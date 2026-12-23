"""Exploration of the full Amazon route and package files. Writes results/explore.json.

    python experiments/explore.py      (needs the --full download)
"""
import json
import sys
from collections import Counter
from datetime import datetime, timedelta
from itertools import combinations
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from fleet.amazon import FILES, iter_routes  # noqa: E402

RAW = ROOT / "data" / "raw"
FMT = "%Y-%m-%d %H:%M:%S"


def pct(values, q=(10, 50, 90)):
    return {f"p{x}": round(float(np.percentile(values, x)), 3) for x in q}


routes = dict(iter_routes(RAW / FILES["route"]))
days, zones, missing, stops = {}, [], 0, []
for r in routes.values():
    drops = [s for s in r["stops"].values() if s["type"] == "Dropoff"]
    named = {s["zone_id"] for s in drops if isinstance(s["zone_id"], str)}
    stops.append(len(drops))
    zones.append(len(named))
    missing += sum(not isinstance(s["zone_id"], str) for s in drops)
    days.setdefault((r["station_code"], r["date_YYYY_MM_DD"]), []).append(named)
shared = [bool(a & b) for group in days.values() for a, b in combinations(group, 2)]

fill, windowed, service, volume = [], [], [], []
lengths, status = [], Counter()
packages = impossible = 0
for route_id, by_stop in iter_routes(RAW / FILES["packages"]):
    r = routes[route_id]
    leave = datetime.strptime(f"{r['date_YYYY_MM_DD']} {r['departure_time_utc']}", FMT)
    total = n_window = seconds = 0.0
    for stop in by_stop.values():
        for p in stop.values():
            d = p["dimensions"]
            v = d["depth_cm"] * d["height_cm"] * d["width_cm"]
            total += v
            volume.append(v / 1000)
            seconds += p["planned_service_time_seconds"]
            status[p["scan_status"]] += 1
            packages += 1
            start, end = p["time_window"]["start_time_utc"], p["time_window"]["end_time_utc"]
            if isinstance(end, str):
                n_window += 1
                a, b = datetime.strptime(start, FMT), datetime.strptime(end, FMT)
                lengths.append((b - a) / timedelta(hours=1))
                impossible += b <= leave
    fill.append(total / r["executor_capacity_cm3"])
    windowed.append(n_window)
    service.append(seconds / 3600)

out = {
    "routes": len(routes),
    "depot_days": len(days),
    "depot_days_with_3_or_more_vans": sum(len(g) >= 3 for g in days.values()),
    "van_pairs_sharing_a_zone": float(np.mean(shared)),
    "stops_per_route": pct(stops),
    "zones_per_route": pct(zones),
    "stops_without_zone": missing / sum(stops),
    "packages": packages,
    "scan_status": dict(status),
    "van_fill": pct(fill) | {"share_over_100pct": float(np.mean(np.array(fill) > 1))},
    "package_litres": pct(volume),
    "service_hours_per_route": pct(service),
    "windowed_packages_per_route": pct(windowed),
    "windowed_share": sum(windowed) / packages,
    "window_hours": pct(lengths, (1, 10, 50, 90)),
    "windows_ending_before_departure": impossible,
}
(ROOT / "results").mkdir(exist_ok=True)
(ROOT / "results" / "explore.json").write_text(json.dumps(out, indent=2))
print(json.dumps(out, indent=2))
