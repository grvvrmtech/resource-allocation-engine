"""Compiled problem and the single route evaluator.

Every strategy prices routes through `Problem.route_cost`, so differences in results
come from the algorithms, not from different definitions of cost.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import inf

import numpy as np

from .models import Instance
from .travel import km, shortest_paths

EPS = 1e-6


@dataclass
class Stop:
    order: int
    arrive: float
    start: float  # service start, after any wait
    leave: float
    late_min: float


class Problem:
    """drive[a][b]: driving minutes between orders. first[k][o]: yard, depot, order.
    last[k][o]: order back to the yard. Costs use expected minutes; schedules use
    minutes times the planning buffer."""

    def __init__(self, inst: Instance):
        self.inst = inst
        self.trucks, self.orders, cfg = inst.trucks, inst.orders, inst.config
        self.cfg, self.n, self.m = cfg, len(self.orders), len(self.trucks)
        self._build_travel()
        mult = [cfg.priority_multiplier[o.priority - 1] for o in self.orders]
        self.late_rate = [cfg.late_per_min * x for x in mult]
        self.outsource = [(cfg.outsource_base + cfg.outsource_per_stop * o.stops
                           + cfg.outsource_per_l * o.volume_l) * x for o, x in zip(self.orders, mult)]
        self.rate = [t.cost_per_min * cfg.drive_cost_factor for t in self.trucks]
        self.capable = [[set(o.needs) <= set(t.capabilities) for o in self.orders] for t in self.trucks]
        # Service time stretches with the buffer only for the part spent driving
        self.service = [o.service_min + o.drive_min * (cfg.travel_buffer - 1) for o in self.orders]

    def _build_travel(self) -> None:
        inst, n = self.inst, self.n
        tr = inst.travel

        def estimate(a, b):
            return tr.base_min + tr.per_km * km(a, b)

        places = [inst.depot] + [(o.lat, o.lon) for o in self.orders]
        rows = [0] + [o.matrix_index for o in self.orders]
        full = np.zeros((n + 1, n + 1))
        for i in range(n + 1):
            for j in range(n + 1):
                if i != j:
                    a, b = rows[i], rows[j]
                    known = tr.minutes and a is not None and b is not None
                    full[i][j] = tr.minutes[a][b] if known else estimate(places[i], places[j])
        inside = np.array([0.0] + [o.drive_min for o in self.orders])
        full = shortest_paths(full, inside)
        # Yard legs are estimates too; take the best way in and out so the no-shortcut rule still holds
        first, last = [], []
        for t in self.trucks:
            yard = (t.lat, t.lon)
            out = estimate(yard, inst.depot) + full[0, 1:]
            back = np.array([estimate(p, yard) for p in places[1:]])
            if n:
                back = np.minimum(back, (full[1:, 1:] + inside[None, 1:] + back[None, :]).min(axis=1))
            first.append(out.tolist())
            last.append(back.tolist())
        self.first, self.last = first, last
        self.drive = full[1:, 1:].tolist()

    # ---- routes ----------------------------------------------------------
    def route_cost(self, k: int, route: list[int]) -> float:
        """Cost in rupees, or inf if any hard constraint H1-H5 fails."""
        if not route:
            return 0.0
        truck, orders, buffer = self.trucks[k], self.orders, self.cfg.travel_buffer
        if len(route) > truck.max_stops:
            return inf
        capable, load = self.capable[k], 0.0
        for o in route:
            if not capable[o]:
                return inf
            load += orders[o].volume_l
        if load > truck.capacity_l + EPS:
            return inf
        leg = self.first[k][route[0]]
        t = truck.shift_start + self.cfg.load_min + leg * buffer
        minutes, late, prev = leg, 0.0, -1
        for o in route:
            if prev >= 0:
                leg = self.drive[prev][o]
                t += leg * buffer
                minutes += leg
            order = orders[o]
            if t > order.close + EPS:
                return inf
            if t > order.due:
                late += (t - order.due) * self.late_rate[o]
            t = max(t, order.ready) + self.service[o]
            minutes += order.drive_min
            prev = o
        leg = self.last[k][prev]
        if t + leg * buffer > truck.shift_end + EPS:
            return inf
        return truck.fixed_cost + self.rate[k] * (minutes + leg) + late

    def schedule(self, k: int, route: list[int]) -> list[Stop]:
        """Timed stops. Timing only; does not check feasibility."""
        buffer, out, prev = self.cfg.travel_buffer, [], None
        t = self.trucks[k].shift_start + self.cfg.load_min
        for o in route:
            t += (self.first[k][o] if prev is None else self.drive[prev][o]) * buffer
            order = self.orders[o]
            start = max(t, order.ready)
            leave = start + self.service[o]
            out.append(Stop(o, t, start, leave, max(0.0, t - order.due)))
            t, prev = leave, o
        return out

    def drive_minutes(self, k: int, route: list[int]) -> float:
        if not route:
            return 0.0
        return (self.first[k][route[0]] + sum(self.drive[a][b] for a, b in zip(route, route[1:]))
                + sum(self.orders[o].drive_min for o in route) + self.last[k][route[-1]])

    def best_insertion(self, k: int, route: list[int], o: int) -> tuple[float, int]:
        """Cheapest (added cost, position) for order o; inf if it cannot fit."""
        truck = self.trucks[k]
        if not self.capable[k][o] or len(route) >= truck.max_stops:
            return inf, -1
        if sum(self.orders[x].volume_l for x in route) + self.orders[o].volume_l > truck.capacity_l + EPS:
            return inf, -1
        base, best, pos = self.route_cost(k, route), inf, -1
        for i in range(len(route) + 1):
            cost = self.route_cost(k, route[:i] + [o] + route[i:]) - base
            if cost < best:
                best, pos = cost, i
        return best, pos

    def plan_cost(self, routes: dict[int, list[int]]) -> float:
        served = {o for r in routes.values() for o in r}
        return (sum(self.route_cost(k, r) for k, r in routes.items())
                + sum(self.outsource[o] for o in range(self.n) if o not in served))
