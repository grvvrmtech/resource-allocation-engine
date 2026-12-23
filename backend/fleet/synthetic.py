"""Synthetic days in Amazon's record format, sized to match the published statistics.

They pass through the same loader as real data, so demos and tests exercise the real path.
"""
from __future__ import annotations

import uuid
from random import Random

import numpy as np

from .travel import km

DEPOT = (30.45, -97.65)


def synthetic_records(seed: int, vans: int = 3, stops_mean: int = 148) -> dict[str, dict]:
    rng, ids = np.random.default_rng(seed), Random(seed)
    out = {}
    for v in range(vans):
        n = int(np.clip(rng.normal(stops_mean, 0.2 * stops_mean), 0.4 * stops_mean, 1.6 * stops_mean))
        angle, reach = rng.uniform(0, 2 * np.pi), rng.uniform(9, 20)
        centre = np.array([DEPOT[0] + reach * np.sin(angle) / 111, DEPOT[1] + reach * np.cos(angle) / 96])
        zones = max(4, int(rng.normal(20, 4) * stops_mean / 148))
        zone_pos = centre + rng.normal(0, 1.6, (zones, 2)) / [111, 96]
        names = ["DE"] + [f"{a}{b}" for a in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" for b in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                          if a + b != "DE"][:n]
        stops = {"DE": {"lat": DEPOT[0], "lng": DEPOT[1], "type": "Station", "zone_id": float("nan")}}
        packages = {"DE": {}}
        for i, sid in enumerate(names[1:]):
            z = i % zones
            p = zone_pos[z] + rng.normal(0, 0.25, 2) / [111, 96]
            stops[sid] = {"lat": round(float(p[0]), 6), "lng": round(float(p[1]), 6), "type": "Dropoff",
                          "zone_id": float("nan") if rng.random() < 0.007 else f"S{v + 1}-{z // 5 + 1}.{z % 5 + 1}A"}
            packages[sid] = {}
            for _ in range(1 + rng.poisson(0.6)):
                litres = float(np.clip(rng.lognormal(np.log(5.7), 1.15), 0.3, 150))
                window = {"start_time_utc": float("nan"), "end_time_utc": float("nan")}
                if rng.random() < 0.078:
                    start = int(rng.choice([13, 14, 15]))  # 08:00-10:00 local
                    end = start + int(rng.choice([4, 7, 8, 9], p=[0.1, 0.2, 0.5, 0.2]))
                    window = {"start_time_utc": f"2018-08-01 {start}:00:00",
                              "end_time_utc": f"2018-08-01 {end}:00:00" if end < 24 else "2018-08-02 00:00:00"}
                packages[sid][f"PackageID_{uuid.UUID(int=ids.getrandbits(128))}"] = {
                    "scan_status": "DELIVERED", "time_window": window,
                    "planned_service_time_seconds": round(float(rng.lognormal(np.log(52), 0.7)), 1),
                    "dimensions": {"depth_cm": round(litres * 1000 / 600, 2), "height_cm": 20.0, "width_cm": 30.0}}
        pos = {s: (x["lat"], x["lng"]) for s, x in stops.items()}
        travel = {a: {b: 0 if a == b else round(float((0.6 + 1.6 * km(pos[a], pos[b])) * 60 * rng.uniform(0.85, 1.2)), 1)
                      for b in pos} for a in pos}
        out[f"RouteID_{uuid.UUID(int=ids.getrandbits(128))}"] = {
            "route": {"station_code": "SYN1", "date_YYYY_MM_DD": "2018-08-01", "departure_time_utc": "14:00:00",
                      "executor_capacity_cm3": 3313071.0, "route_score": "High", "stops": stops},
            "packages": packages, "travel": travel}
    return out
