"""Independent plan checker.

Written separately from Problem.route_cost on purpose: it recomputes everything from
the instance step by step, so a bug in the cost engine cannot hide itself.
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import Plan
from .problem import Problem

TOL = 1e-3


@dataclass
class Report:
    checks: int
    violations: list[str]
    cost: float

    @property
    def satisfaction(self) -> float:
        return 1 - len(self.violations) / self.checks if self.checks else 1.0


def validate(p: Problem, plan: Plan) -> Report:
    inst, cfg = p.inst, p.inst.config
    checks, bad = 0, []

    def check(ok: bool, message: str) -> None:
        nonlocal checks
        checks += 1
        if not ok:
            bad.append(message)

    seen: dict[int, int] = {}
    cost = 0.0
    for k, route in plan.routes.items():
        truck = inst.trucks[k]
        if not route:
            continue
        clock = truck.shift_start + cfg.load_min
        driving = volume = 0.0
        previous = None
        for o in route:
            order = inst.orders[o]
            seen[o] = seen.get(o, 0) + 1
            for need in order.needs:
                check(need in truck.capabilities, f"H1 {truck.id} lacks {need} for {order.id}")
            leg = p.first[k][o] if previous is None else p.drive[previous][o]
            driving += leg + order.drive_min
            clock += leg * cfg.travel_buffer
            check(clock <= order.close + TOL, f"H3 {truck.id} reaches {order.id} after closing")
            cost += max(0.0, clock - order.due) * cfg.late_per_min * cfg.priority_multiplier[order.priority - 1]
            clock = max(clock, order.ready)
            clock += (order.service_min - order.drive_min) + order.drive_min * cfg.travel_buffer
            volume += order.volume_l
            previous = o
        driving += p.last[k][previous]
        clock += p.last[k][previous] * cfg.travel_buffer
        check(volume <= truck.capacity_l + TOL, f"H2 {truck.id} overloaded: {volume:.0f} l")
        check(clock <= truck.shift_end + TOL, f"H4 {truck.id} returns after its shift")
        check(len(route) <= truck.max_stops, f"H5 {truck.id} has too many orders")
        cost += truck.fixed_cost + driving * truck.cost_per_min * cfg.drive_cost_factor
    for o, order in enumerate(inst.orders):
        check(seen.get(o, 0) <= 1, f"H6 {order.id} delivered more than once")
        if o not in seen:
            cost += ((cfg.outsource_base + cfg.outsource_per_stop * order.stops + cfg.outsource_per_l * order.volume_l)
                     * cfg.priority_multiplier[order.priority - 1])
    return Report(checks, bad, cost)
