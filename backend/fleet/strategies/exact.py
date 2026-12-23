"""Exact method: column generation, then integer route selection.

1. Solve the LP over a small pool of routes; its duals price each order and truck class.
2. Ask the pricer for routes that would improve the LP. Repeat until none exist. The LP
   value is then a true lower bound on any plan.
3. Pick whole routes with a MILP over the pool, giving a good plan.
4. If a gap remains, list *every* route whose reduced cost is below the gap. No better
   plan can use any other route, so the MILP over that list is provably optimal.
"""
from __future__ import annotations

import time
from math import inf

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp
from scipy.sparse import csr_matrix

from ..models import Plan
from ..problem import Problem
from .lns import large_neighbourhood_search
from .pricing import ClassPricer, Column, OutOfBudget

TOL = 0.01  # rupees
MAX_LISTED = 40_000  # HiGHS ignores its time limit while loading far bigger models than this


class _Master:
    def __init__(self, p: Problem, sizes: list[int]):
        self.p, self.sizes = p, sizes
        self.columns: list[Column] = []
        self.known: set[tuple] = set()

    def add(self, c: Column) -> bool:
        key = (c.cls, c.route)
        if key in self.known or c.cost == inf:
            return False
        self.known.add(key)
        self.columns.append(c)
        return True

    def _matrix(self, columns: list[Column]):
        n, r = self.p.n, len(columns)
        rows, cols, data = [], [], []
        for j, c in enumerate(columns):
            rows += [*c.route, n + c.cls]
            cols += [j] * (len(c.route) + 1)
            data += [-1.0] * len(c.route) + [1.0]
        rows += range(n)  # outsourcing variables
        cols += range(r, r + n)
        data += [-1.0] * n
        a = csr_matrix((data, (rows, cols)), shape=(n + len(self.sizes), r + n))
        b = np.concatenate([-np.ones(n), self.sizes])
        cost = np.array([c.cost for c in columns] + self.p.outsource)
        return cost, a, b

    def lp(self) -> tuple[float, list[float], list[float]]:
        cost, a, b = self._matrix(self.columns)
        res = linprog(cost, A_ub=a, b_ub=b, bounds=(0, None), method="highs")
        if res.status != 0:
            raise RuntimeError(f"LP failed: {res.message}")
        dual = res.ineqlin.marginals
        n = self.p.n
        return res.fun, [max(0.0, -x) for x in dual[:n]], [min(0.0, x) for x in dual[n:]]

    def integer(self, columns: list[Column], limit_s: float) -> tuple[list[Column] | None, float]:
        """Best whole-route selection and a proven bound over these columns."""
        cost, a, b = self._matrix(columns)
        res = milp(cost, constraints=LinearConstraint(a, -np.inf, b), integrality=np.ones(len(cost)),
                   bounds=Bounds(0, 1), options={"time_limit": max(1.0, limit_s), "mip_rel_gap": 0.0})
        if res.x is None:
            return None, -inf
        bound = res.mip_dual_bound if res.mip_dual_bound is not None else -inf
        return [c for c, x in zip(columns, res.x) if x > 0.5], float(bound)


def _classes(p: Problem) -> list[list[int]]:
    groups: dict[tuple, list[int]] = {}
    for k, t in enumerate(p.trucks):
        groups.setdefault(t.class_key, []).append(k)
    return list(groups.values())


def _to_routes(p: Problem, chosen: list[Column], classes: list[list[int]]) -> dict[int, list[int]]:
    """Hand routes to real trucks and drop any repeat visit (never costs more; see travel.py)."""
    free = [list(c) for c in classes]
    routes, seen = {}, set()
    for c in chosen:
        route = [o for o in c.route if o not in seen]
        seen.update(route)
        if route:
            routes[free[c.cls].pop(0)] = route
    return routes


def exact(p: Problem, time_limit_s: float = 60.0) -> Plan:
    deadline = time.perf_counter() + time_limit_s
    start = large_neighbourhood_search(p)
    if not p.n or not p.m:
        total = sum(p.outsource)
        return Plan({}, lower_bound=total, status="optimal", order_prices=dict(enumerate(p.outsource)),
                    class_prices=[])
    best, upper = start.routes, p.plan_cost(start.routes)
    classes = _classes(p)
    class_of = {k: i for i, group in enumerate(classes) for k in group}
    master = _Master(p, [len(c) for c in classes])
    pricers = [ClassPricer(p, i, group[0]) for i, group in enumerate(classes)]
    for k, r in best.items():
        master.add(Column(class_of[k], tuple(r), p.route_cost(k, r)))
    for pricer in pricers:
        for o in pricer.usable:
            master.add(Column(pricer.cls, (o,), p.route_cost(pricer.k, [o])))

    trace = {"rounds": 0, "start_cost": round(upper, 2)}
    lower, beam, converged = -inf, 12, False
    value, prices, class_prices = master.lp()
    try:
        while not converged:
            trace["rounds"] += 1
            added, slack = 0, 0.0
            for i, pricer in enumerate(pricers):
                routes = pricer.generate(prices, class_prices[i], beam=beam, deadline=deadline)
                if routes:
                    slack += len(classes[i]) * routes[0][0]
                    added += sum(master.add(c) for _, c in routes[:40])
            if beam is None:
                # Exact pricing: LP value plus the best possible improvement is a valid bound
                lower = max(lower, value + slack)
                converged = added == 0
            elif added == 0:
                beam = None  # the quick search is exhausted; confirm with the exact one
            if added:
                value, prices, class_prices = master.lp()
    except OutOfBudget:
        trace["stopped"] = "pricing ran out of time"
    trace["lp_value"], trace["routes_generated"] = round(value, 2), len(master.columns)

    def improve(columns: list[Column]) -> float:
        nonlocal best, upper
        chosen, bound = master.integer(columns, deadline - time.perf_counter())
        if chosen is not None:
            routes = _to_routes(p, chosen, classes)
            if (cost := p.plan_cost(routes)) < upper - 1e-9:
                best, upper = routes, cost
        return bound

    improve(master.columns)
    if converged and upper - lower > TOL:
        gap = upper - lower
        try:
            columns: list[Column] = []
            for i, pricer in enumerate(pricers):
                columns += [c for _, c in pricer.generate(prices, class_prices[i], threshold=gap + TOL,
                                                          all_sets=True, deadline=deadline)]
                if len(columns) > MAX_LISTED:
                    raise OutOfBudget
            trace["routes_listed"] = len(columns)
            lower = max(lower, min(improve(columns), upper))
        except OutOfBudget:
            trace["stopped"] = "too many routes to list"
    optimal = upper - lower <= TOL
    return Plan(best, lower_bound=None if lower == -inf else min(lower, upper),
                status="optimal" if optimal else "bounded" if lower > -inf else "heuristic",
                order_prices=dict(enumerate(prices)) if converged else None,
                class_prices=[{"kind": p.trucks[g[0]].kind, "yard": p.trucks[g[0]].yard,
                               "shift_start": p.trucks[g[0]].shift_start, "trucks": [p.trucks[k].id for k in g],
                               "price": round(-class_prices[i], 2)} for i, g in enumerate(classes)]
                if converged else None, trace=trace)
