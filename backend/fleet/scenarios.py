"""Planning days and scenarios.

The data supplies orders, volumes, windows and travel times. Everything here (fleet,
costs, refrigeration, priorities) is our assumption, applied the same way to every day.
"""
from __future__ import annotations

import copy
import json
from dataclasses import asdict
from functools import lru_cache
from math import cos, pi, radians, sin
from pathlib import Path

import numpy as np

from .blocks import Day, build_day
from .models import Config, Instance, Order, Travel, Truck
from .synthetic import synthetic_records

PROCESSED = Path(__file__).resolve().parents[2] / "data" / "processed"
SYNTHETIC_DAYS = [f"synthetic-{i}" for i in range(1, 6)]

# kind: litres, activation rupees, rupees per driving minute, capabilities
KINDS = {
    "small": (1000, 500, 4.0, []),
    "medium": (1700, 700, 5.5, ["liftgate"]),
    "reefer": (1300, 950, 7.0, ["reefer"]),
    "large": (2600, 1000, 8.0, ["liftgate"]),
}
MIX = ["medium", "small", "reefer", "medium", "large", "small", "reefer", "medium"]
SHIFTS = [(510, 870), (660, 1020)]  # 08:30-14:30 and 11:00-17:00
YARDS = [("North yard", 60, 6.0), ("West yard", 190, 8.0), ("South yard", 300, 5.0)]  # bearing, km from depot

SCENARIOS = {
    "normal": dict(label="Normal day", trucks=8,
                   about="Three vans' worth of work and eight part-day trucks."),
    "few_trucks": dict(label="Short of trucks", trucks=4,
                       about="Half the fleet is missing, so choosing what to outsource matters."),
    "cold_rush": dict(label="Cold chain rush", trucks=8, cold=0.45,
                      about="Nearly half the orders need refrigeration, but only two trucks have it."),
    "tight_windows": dict(label="Tight windows", trucks=8, window_h=2.0,
                          about="Every order gets a two-hour window. Amazon's own windows are mostly eight hours."),
    "single_drop": dict(label="One drop per truck", trucks=8, max_stops=1,
                        about="Each truck makes one delivery. Here Hungarian is provably optimal."),
}


def day_names() -> list[str]:
    return sorted(p.stem for p in PROCESSED.glob("*.json")) + SYNTHETIC_DAYS


@lru_cache(maxsize=64)
def _load_day(name: str) -> Day:
    if name in SYNTHETIC_DAYS:
        return build_day(synthetic_records(int(name.split("-")[1])), name, "synthetic")
    path = PROCESSED / f"{name}.json"
    if name not in {p.stem for p in PROCESSED.glob("*.json")}:  # also blocks path tricks in the name
        raise ValueError(f"unknown day '{name}'")
    raw = json.loads(path.read_text())
    return Day(raw["name"], raw["source"], tuple(raw["depot"]), [Order(**o) for o in raw["orders"]],
               Travel(**raw["travel"]), raw["stats"])


def load_day(name: str) -> Day:
    return copy.deepcopy(_load_day(name))


def save_day(day: Day) -> Path:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    path = PROCESSED / f"{day.name}.json"
    path.write_text(json.dumps(asdict(day)))
    return path


def build_fleet(depot: tuple[float, float], count: int, max_stops: int = 7) -> list[Truck]:
    fleet = []
    for i in range(count):
        kind = MIX[i % len(MIX)]
        litres, fixed, per_min, caps = KINDS[kind]
        yard, bearing, dist = YARDS[i % len(YARDS)]
        start, end = SHIFTS[(i // 2) % 2]
        fleet.append(Truck(
            id=f"T{i + 1:02d}", lat=round(depot[0] + dist * cos(bearing * pi / 180) / 111.2, 5),
            lon=round(depot[1] + dist * sin(bearing * pi / 180) / (111.2 * cos(radians(depot[0]))), 5),
            capacity_l=litres, shift_start=start, shift_end=end, fixed_cost=fixed, cost_per_min=per_min,
            capabilities=list(caps), max_stops=max_stops, kind=kind, yard=yard))
    return fleet


def make_instance(day: str = "synthetic-1", scenario: str = "normal", trucks: int | None = None,
                  orders: int | None = None, seed: int = 0, config: Config | None = None) -> Instance:
    return from_day(load_day(day), scenario, trucks, orders, seed, config)


def from_day(d: Day, scenario: str = "normal", trucks: int | None = None, orders: int | None = None,
             seed: int = 0, config: Config | None = None) -> Instance:
    """A day plus a scenario. `orders` keeps a random subset, for size experiments."""
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario '{scenario}'")
    spec = SCENARIOS[scenario]
    rng = np.random.default_rng([seed, sum(map(ord, d.name))])
    chosen = d.orders
    for o in chosen:  # drawn for every order first, so a subset keeps the same attributes
        u = rng.random(3)
        if u[0] < spec.get("cold", 0.15):
            o.needs = ["reefer"]
        elif u[1] < 0.12:
            o.needs = ["liftgate"]
        o.priority = 1 if u[2] < 0.7 else 2 if u[2] < 0.9 else 3
        if "window_h" in spec:
            # Slot start drawn inside the working day, then kept inside the customer's own window
            length = spec["window_h"] * 60
            o.ready = round(min(max(o.ready, float(rng.uniform(540, 840))), max(o.ready, o.close - length)), 1)
            o.close = round(min(o.close, o.ready + length), 1)
            o.due = round(o.ready + 0.6 * (o.close - o.ready), 1)
    if orders is not None and orders < len(chosen):
        keep = sorted(rng.choice(len(chosen), orders, replace=False))
        chosen = [chosen[i] for i in keep]
    fleet = build_fleet(d.depot, spec["trucks"] if trucks is None else trucks, spec.get("max_stops", 7))
    return Instance(fleet, chosen, d.depot, d.travel, config or Config(),
                    name=f"{d.name}/{scenario}", source=d.source)
