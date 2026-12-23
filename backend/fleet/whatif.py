"""What-if changes to a day, and a delay simulation for finished plans."""
from __future__ import annotations

import copy

import numpy as np

from .models import Instance, Plan
from .problem import Problem


def _breakdown(i: Instance) -> None:
    if not i.trucks:
        raise ValueError("there is no truck left to break down")
    i.trucks.pop(max(range(len(i.trucks)), key=lambda k: i.trucks[k].capacity_l))


def _extra_reefer(i: Instance) -> None:
    source = next((t for t in i.trucks if "reefer" in t.capabilities), None)
    if source is None:
        raise ValueError("this fleet has no refrigerated truck to copy")
    extra = copy.deepcopy(source)
    taken, n = {t.id for t in i.trucks}, len(i.trucks) + 1
    while f"T{n:02d}" in taken:
        n += 1
    extra.id = f"T{n:02d}"
    i.trucks.append(extra)


def _shift(i: Instance, minutes: float) -> None:
    for t in i.trucks:
        t.shift_end += minutes


def _windows(i: Instance, minutes: float) -> None:
    for o in i.orders:
        o.close = max(o.ready, o.close + minutes)
        o.due = min(max(o.ready, o.due + minutes), o.close)


def _capacity(i: Instance, factor: float) -> None:
    for t in i.trucks:
        t.capacity_l *= factor


WHAT_IFS = {
    "breakdown": ("Largest truck breaks down", _breakdown),
    "extra_reefer": ("Hire one more refrigerated truck", _extra_reefer),
    "overtime": ("Extend every shift by an hour", lambda i: _shift(i, 60)),
    "shorter_shift": ("Cut every shift by an hour", lambda i: _shift(i, -60)),
    "wider_windows": ("Customers accept deliveries an hour later", lambda i: _windows(i, 60)),
    "tighter_windows": ("Customers stop accepting an hour earlier", lambda i: _windows(i, -60)),
    "bigger_vans": ("Every truck holds 20% more", lambda i: _capacity(i, 1.2)),
}


def apply(inst: Instance, change: str) -> Instance:
    if change not in WHAT_IFS:
        raise ValueError(f"unknown what-if '{change}'")
    out = copy.deepcopy(inst)
    WHAT_IFS[change][1](out)
    return out


def simulate(p: Problem, plan: Plan, runs: int = 500, sd: float = 0.2, mean: float = 1.0, seed: int = 0) -> dict:
    """Replay a fixed plan with random travel and service times.

    Each day has a shared traffic factor and each leg its own noise. A truck reaching a closed
    customer brings the order back and it is outsourced at full price. Finishing after the
    shift is recorded as overtime, not forbidden: the driver is already on the road.
    """
    rng = np.random.default_rng(seed)
    routes = {k: r for k, r in plan.routes.items() if r}
    served = [o for r in routes.values() for o in r]
    fixed = sum(p.trucks[k].fixed_cost for k in routes) + sum(
        p.outsource[o] for o in range(p.n) if o not in set(served))
    costs, late, failed, overtime = [], 0, 0, 0
    # Lognormal factors with the requested mean and spread
    s2 = np.log(1 + sd**2)

    def factor() -> float:
        return float(rng.lognormal(-s2 / 2, s2**0.5))

    for _ in range(runs):
        traffic, cost = mean * factor(), fixed
        for k, route in routes.items():
            t, prev = p.trucks[k].shift_start + p.cfg.load_min, None
            for o in route:
                leg = (p.first[k][o] if prev is None else p.drive[prev][o]) * traffic * factor()
                t += leg
                cost += leg * p.rate[k]
                order, prev = p.orders[o], o
                if t > order.close:
                    failed += 1
                    cost += p.outsource[o]
                    continue
                if t > order.due:
                    late += 1
                    cost += (t - order.due) * p.late_rate[o]
                inside = order.drive_min * traffic
                t = max(t, order.ready) + (order.service_min - order.drive_min) * factor() + inside
                cost += inside * p.rate[k]
            leg = p.last[k][prev] * traffic * factor()
            t += leg
            cost += leg * p.rate[k]
            overtime += t > p.trucks[k].shift_end
        costs.append(cost)
    total = max(1, len(served) * runs)
    return {"mean_cost": round(float(np.mean(costs)), 2) if costs else round(fixed, 2),
            "p95_cost": round(float(np.percentile(costs, 95)), 2) if costs else round(fixed, 2),
            "on_time_pct": round(100 * (1 - (late + failed) / total), 2),
            "failed_pct": round(100 * failed / total, 2),
            "overtime_pct": round(100 * overtime / max(1, len(routes) * runs), 2)}
