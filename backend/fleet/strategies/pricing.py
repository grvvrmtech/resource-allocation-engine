"""Route generation for the exact method.

Finds feasible routes for one truck class whose reduced cost is below a threshold:

    reduced cost = route cost - sum of order prices - truck class price

Partial routes are extended one order at a time. Two things keep this fast:
  * a completion bound: the cheapest way any partial route could finish, from a small
    dynamic program that allows repeat visits (so it can only be optimistic);
  * dominance: a partial route is dropped if another at the same place is no worse in
    cost, time, load and set of visited orders.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from math import inf

import numpy as np

from ..problem import EPS, Problem

BUCKET = 5.0  # minutes; completion bounds are computed on this grid, rounded optimistically


class OutOfBudget(Exception):
    """Too many partial routes or too little time to finish exactly."""


@dataclass
class Column:
    cls: int
    route: tuple[int, ...]
    cost: float


class ClassPricer:
    def __init__(self, p: Problem, cls: int, k: int):
        self.p, self.cls, self.k, self.truck = p, cls, k, p.trucks[k]
        self.usable = [o for o in range(p.n) if p.route_cost(k, [o]) < inf]
        t, buffer, rate = self.truck, p.cfg.travel_buffer, p.rate[k]
        self.t0 = t.shift_start + p.cfg.load_min
        n, u = len(self.usable), self.usable
        self.buckets = int((t.shift_end - self.t0) // BUCKET) + 2
        if not n:
            return
        orders = [p.orders[o] for o in u]
        close, due, ready = (np.array([getattr(x, f) for x in orders]) for f in ("close", "due", "ready"))
        inside = np.array([x.drive_min for x in orders])
        service = np.array([p.service[o] for o in u])
        late = np.array([p.late_rate[o] for o in u])
        drive = np.array([[p.drive[a][b] for b in u] for a in u])
        last = np.array([p.last[k][o] for o in u])
        clock = self.t0 + BUCKET * np.arange(self.buckets)
        arrive = clock[None, :, None] + buffer * drive[:, None, :]  # [from, bucket, to]
        leave = np.maximum(arrive, ready) + service
        self.step = rate * (drive[:, None, :] + inside) + np.maximum(0.0, arrive - due) * late
        ok = (arrive <= close + EPS) & (leave + buffer * last <= t.shift_end + EPS)
        ok &= ~np.eye(n, dtype=bool)[:, None, :]
        self.step[~ok] = inf
        self.to_bucket = np.clip(((leave - self.t0) // BUCKET).astype(int), 0, self.buckets - 1)
        self.finish = np.where(clock[None, :] + buffer * last[:, None] <= t.shift_end + EPS,
                               rate * last[:, None], inf)
        self.index = {o: i for i, o in enumerate(u)}

    def _completion(self, price: np.ndarray) -> list[list[list[float]]]:
        """bound[s][i][b]: least extra reduced cost from order i at time bucket b, s more stops allowed."""
        layer, out = self.finish, [self.finish]
        columns = np.arange(len(self.usable))
        for _ in range(self.truck.max_stops - 1):
            onward = self.step - price + layer[columns, self.to_bucket]
            layer = np.minimum(self.finish, onward.min(axis=2))
            out.append(layer)
        return [x.tolist() for x in out]

    def generate(self, order_price: list[float], class_price: float, threshold: float = -1e-6,
                 beam: int | None = None, all_sets: bool = False, limit: int = 400_000,
                 deadline: float = inf) -> list[tuple[float, Column]]:
        """Routes with reduced cost below `threshold`, best first.

        beam: keep only the best few partial routes per order (fast, may miss some).
        all_sets: keep the best route for every *set* of orders, for full enumeration.
        """
        if not self.usable:
            return []
        p, k, truck = self.p, self.k, self.truck
        orders, buffer, rate = p.orders, p.cfg.travel_buffer, p.rate[k]
        bound = self._completion(np.array([order_price[o] for o in self.usable]))
        base = truck.fixed_cost - class_price
        found: dict[int, tuple[float, tuple[int, ...]]] = {}
        made = 0

        def extend(o: int, leg: float, rc: float, t: float, load: float, mask: int, path: tuple, stops: int):
            """Add order o; returns the new partial route, or None if it cannot lead anywhere useful."""
            order = orders[o]
            t += leg * buffer
            load += order.volume_l
            if t > order.close + EPS or load > truck.capacity_l + EPS:
                return None
            rc += rate * (leg + order.drive_min) - order_price[o]
            if t > order.due:
                rc += (t - order.due) * p.late_rate[o]
            t = max(t, order.ready) + p.service[o]
            i, b = self.index[o], int((t - self.t0) // BUCKET)
            if b >= self.buckets or rc + bound[truck.max_stops - stops][i][b] >= threshold:
                return None
            return rc, t, load, mask | (1 << o), path + (o,)

        layer: dict[int, list[tuple]] = {}
        for o in self.usable:
            label = extend(o, p.first[k][o], base, self.t0, 0.0, 0, (), 1)
            if label:
                layer[o] = [label]
        stops = 1
        while layer:
            nxt: dict[int, list[tuple]] = {}
            for o, labels in layer.items():
                back = p.last[k][o]
                for rc, t, load, mask, path in labels:
                    if t + back * buffer <= truck.shift_end + EPS:
                        total = rc + rate * back
                        if total < threshold and total < found.get(mask, (inf,))[0]:
                            found[mask] = (total, path)
                    if stops == truck.max_stops:
                        continue
                    row = p.drive[o]
                    for nx in self.usable:
                        if mask >> nx & 1:
                            continue
                        label = extend(nx, row[nx], rc, t, load, mask, path, stops + 1)
                        if label:
                            made += 1
                            nxt.setdefault(nx, []).append(label)
                if made > limit or time.perf_counter() > deadline:
                    raise OutOfBudget
            layer = {o: _undominated(labels, beam, all_sets, deadline) for o, labels in nxt.items()}
            stops += 1
        ranked = sorted(found.values())
        return [(rc, Column(self.cls, path, p.route_cost(k, list(path)))) for rc, path in ranked]


def _undominated(labels: list[tuple], beam: int | None, all_sets: bool, deadline: float) -> list[tuple]:
    labels.sort(key=lambda x: x[0])
    if beam:
        labels = labels[:beam * 4]
    kept: list[tuple] = []
    if all_sets:  # only compare partial routes that visited exactly the same orders
        by_set: dict[int, list[tuple]] = {}
        for x in labels:
            group = by_set.setdefault(x[3], [])
            if not any(y[1] <= x[1] for y in group):
                group.append(x)
                kept.append(x)
        return kept
    for i, x in enumerate(labels):
        if i % 256 == 0 and time.perf_counter() > deadline:  # comparing long lists is the slow part
            raise OutOfBudget
        _, t, load, mask, _ = x
        if not any(y[1] <= t and y[2] <= load and y[3] & mask == y[3] for y in kept):
            kept.append(x)
            if beam and len(kept) >= beam:
                break
    return kept
