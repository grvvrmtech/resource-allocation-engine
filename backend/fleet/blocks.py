"""Turn Amazon route records into a planning day: delivery blocks plus travel times.

A block is a group of neighbouring zones from one van, worth roughly
`target_min` minutes of work. Every package's volume and service time is kept.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

from .models import Order, Travel
from .travel import fit, km, shortest_paths

UTC_OFFSET_H = {"DAU": -5, "DCH": -5, "DBO": -4, "DLA": -7, "DSE": -7, "SYN": -5}  # summer time, 2018
DAY_START, DAY_DUE, DAY_CLOSE = 8 * 60.0, 20 * 60.0, 21 * 60.0  # orders without a window


@dataclass
class Day:
    name: str
    source: str
    depot: tuple[float, float]
    orders: list[Order]
    travel: Travel
    stats: dict = field(default_factory=dict)


@dataclass
class _Stop:
    id: str
    pos: tuple[float, float]
    zone: str
    volume_l: float
    service: float
    packages: int
    windows: list[tuple[float, float]]


def _local_minutes(stamp: str, date: str, offset_h: int) -> float:
    delta = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S") - datetime.strptime(date, "%Y-%m-%d")
    return delta.total_seconds() / 60 + offset_h * 60


def _read_stops(record: dict) -> tuple[str, tuple[float, float], list[_Stop]]:
    route, packages = record["route"], record["packages"]
    offset = UTC_OFFSET_H[route["station_code"][:3]]
    station, depot, stops = "", (0.0, 0.0), []
    for sid, s in route["stops"].items():
        pos = (s["lat"], s["lng"])
        if s["type"] == "Station":
            station, depot = sid, pos
            continue
        volume = service = 0.0
        windows, items = [], packages.get(sid, {})
        for p in items.values():
            d, w = p["dimensions"], p["time_window"]
            volume += d["depth_cm"] * d["height_cm"] * d["width_cm"] / 1000
            service += p["planned_service_time_seconds"] / 60
            if isinstance(w["end_time_utc"], str):
                windows.append((_local_minutes(w["start_time_utc"], route["date_YYYY_MM_DD"], offset),
                                _local_minutes(w["end_time_utc"], route["date_YYYY_MM_DD"], offset)))
        zone = s["zone_id"] if isinstance(s["zone_id"], str) else ""
        if items:
            stops.append(_Stop(sid, pos, zone, volume, service, len(items), windows))
    named = [s for s in stops if s.zone]
    for s in stops:
        if not s.zone:  # 0.7% of stops: use the nearest stop's zone
            s.zone = min(named, key=lambda x: km(x.pos, s.pos)).zone if named else "all"
    return station, depot, stops


def _tour(ids: list[str], start: str, t: dict) -> list[str]:
    """Nearest-neighbour order, beginning with the stop closest to `start`."""
    left, at, out = set(ids), start, []
    while left:
        at = min(left, key=lambda s: (t[at][s], s))
        left.remove(at)
        out.append(at)
    return out


def _group_zones(stops: list[_Stop], station: str, t: dict, target_min: float) -> list[list[_Stop]]:
    zones: dict[str, list[_Stop]] = {}
    for s in stops:
        zones.setdefault(s.zone, []).append(s)
    # Walk zones by nearest neighbour from the depot, closing a block when it is big enough
    centre = {z: min(g, key=lambda s: sum(t[s.id][o.id] for o in g)).id for z, g in zones.items()}
    order = _tour(list(centre.values()), station, t)
    zone_of = {c: z for z, c in centre.items()}
    blocks, current = [], []
    for c in order:
        current = current + zones[zone_of[c]]
        if _work(current, station, t)[1] >= target_min:
            blocks.append(current)
            current = []
    if current:
        if blocks and _work(current, station, t)[1] < target_min / 2:
            blocks[-1] = blocks[-1] + current
        else:
            blocks.append(current)
    return blocks


def _work(stops: list[_Stop], station: str, t: dict) -> tuple[list[str], float]:
    """Path inside the block and the minutes it takes, including service."""
    path = _tour([s.id for s in stops], station, t)
    return path, sum(s.service for s in stops) + sum(t[a][b] for a, b in zip(path, path[1:]))


def _window(stops: list[_Stop], work: float) -> tuple[float, float, float, bool]:
    """(ready, due, close, conflict). Due = start in time to finish before the earliest window ends."""
    windows = [w for s in stops for w in s.windows]
    if not windows:
        return DAY_START, DAY_DUE, DAY_CLOSE, False
    start, end = max(a for a, _ in windows), min(b for _, b in windows)
    conflict = start + work > end  # no single visit suits every window: open at the earliest
    ready = min(a for a, _ in windows) if conflict else start
    ready = max(ready, DAY_START)
    due = max(ready, end - work)
    return ready, due, max(due, end), conflict


def build_day(records: dict[str, dict], name: str, source: str, target_min: float = 40.0) -> Day:
    entry, leave, orders, inside = [], [], [], {}
    distance, minutes, stats = [], [], {"vans": len(records), "window_conflicts": 0}
    depot = (0.0, 0.0)
    for v, (route_id, record) in enumerate(sorted(records.items()), 1):
        station, depot, stops = _read_stops(record)
        t = {a: {b: x / 60 for b, x in row.items()} for a, row in record["travel"].items()}
        pos = {s.id: s.pos for s in stops} | {station: depot}
        for a in pos:
            for b in pos:
                if a != b:
                    distance.append(km(pos[a], pos[b]))
                    minutes.append(t[a][b])
        for b, group in enumerate(_group_zones(stops, station, t, target_min), 1):
            path, work = _work(group, station, t)
            ready, due, close, conflict = _window(group, work)
            stats["window_conflicts"] += conflict
            index = len(orders) + 1
            orders.append(Order(
                id=f"V{v}-B{b:02d}", lat=round(float(np.mean([s.pos[0] for s in group])), 6),
                lon=round(float(np.mean([s.pos[1] for s in group])), 6),
                volume_l=round(sum(s.volume_l for s in group), 1), ready=round(ready, 1), due=round(due, 1),
                close=round(close, 1), service_min=round(work, 2),
                drive_min=round(sum(t[a][c] for a, c in zip(path, path[1:])), 2), stops=len(group),
                packages=sum(s.packages for s in group), label=", ".join(sorted({s.zone for s in group})),
                van=route_id, matrix_index=index))
            entry.append((v, path[0], pos[path[0]]))
            leave.append((v, path[-1], pos[path[-1]]))
        inside[v] = (t, station)
    base, per_km = fit(np.array(distance), np.array(minutes))

    # Block to block = last stop of one to first stop of the next. Real minutes within a van's
    # data, estimated between vans because Amazon does not publish those.
    n = len(orders)
    matrix = np.zeros((n + 1, n + 1))
    for i in range(n):
        v, first, _ = entry[i]
        matrix[0][i + 1] = inside[v][0][inside[v][1]][first]
        w, last, a = leave[i]
        matrix[i + 1][0] = inside[w][0][last][inside[w][1]]
        for j in range(n):
            if i != j:
                u, f, b = entry[j]
                matrix[i + 1][j + 1] = inside[v][0][last][f] if u == w else base + per_km * km(a, b)
    repaired = shortest_paths(matrix, np.array([0.0] + [o.drive_min for o in orders]))
    off = ~np.eye(n + 1, dtype=bool)
    stats |= {"orders": n, "stops": sum(o.stops for o in orders), "packages": sum(o.packages for o in orders),
              "shortcuts_repaired": float(np.mean(matrix[off] - repaired[off] > 0.01))}
    return Day(name, source, depot, orders,
               Travel(round(base, 4), round(per_km, 4), np.round(repaired, 4).tolist()), stats)
