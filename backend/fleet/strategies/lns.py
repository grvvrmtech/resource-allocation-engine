"""Large neighbourhood search: repeatedly tear out part of a good plan and rebuild it.

Stops after a fixed number of iterations, not a time limit, so results do not depend on
the speed of the machine.
"""
from __future__ import annotations

from math import exp, inf
from random import Random

from ..models import Plan
from ..problem import Problem
from .greedy import greedy_insertion
from .hungarian import hungarian_rounds

Routes = dict[int, list[int]]


def large_neighbourhood_search(p: Problem, iterations: int = 1500, seed: int = 0,
                               start: Routes | None = None) -> Plan:
    rng = Random(seed)
    starts = [start] if start else [greedy_insertion(p).routes, hungarian_rounds(p).routes]
    current = {k: [] for k in range(p.m)} | {k: list(r) for k, r in min(starts, key=p.plan_cost).items()}
    cost = {k: p.route_cost(k, r) for k, r in current.items()}
    out = set(range(p.n)) - {o for r in current.values() for o in r}
    total = sum(cost.values()) + sum(p.outsource[o] for o in out)
    best, best_total, found = {k: list(r) for k, r in current.items()}, total, 0
    if not p.n or not p.m:
        return Plan({})
    cache: dict[tuple, tuple[float, int]] = {}  # (truck, route, order) -> insertion

    def insertion(k: int, route: list[int], o: int) -> tuple[float, int]:
        key = (k, tuple(route), o)
        if key not in cache:
            if len(cache) > 400_000:
                cache.clear()
            cache[key] = p.best_insertion(k, route, o)
        return cache[key]

    hot, cold = 0.02 * total, 0.0005 * total
    for i in range(iterations):
        routes = {k: list(r) for k, r in current.items()}
        removed = _destroy(p, routes, rng)
        _repair(p, routes, sorted(removed | out), insertion, noise=rng.choice((0.0, 0.15)), rng=rng)
        served = {o for r in routes.values() for o in r}
        new_cost = {k: cost[k] if r == current[k] else p.route_cost(k, r) for k, r in routes.items()}
        new_out = set(range(p.n)) - served
        new_total = sum(new_cost.values()) + sum(p.outsource[o] for o in new_out)
        heat = hot * (cold / hot) ** (i / iterations)
        # Accept some worse plans early on, to escape local optima
        if new_total < total or rng.random() < exp((total - new_total) / heat):
            current, cost, out, total = routes, new_cost, new_out, new_total
            if total < best_total - 1e-6:
                best, best_total, found = {k: list(r) for k, r in current.items()}, total, i + 1
    return Plan({k: r for k, r in best.items() if r}, trace={"iterations": iterations, "best_found_at": found})


def _destroy(p: Problem, routes: Routes, rng: Random) -> set[int]:
    served = [o for r in routes.values() for o in r]
    if not served:
        return set()
    move = rng.random()
    if move < 0.25:  # empty one truck, the only way to save its activation cost
        k = rng.choice([k for k, r in routes.items() if r])
        removed = set(routes[k])
        routes[k] = []
        return removed
    count = rng.randint(1, max(2, min(12, len(served) * 2 // 5)))
    if move < 0.5:
        removed = set(rng.sample(served, min(count, len(served))))
    elif move < 0.75:  # orders close to each other are the ones worth swapping
        seed = rng.choice(served)
        near = sorted(served, key=lambda o: p.drive[seed][o] if o != seed else -1.0)
        removed = set(near[:count])
    else:  # orders that cost most where they are
        saving = {}
        for k, r in routes.items():
            whole = p.route_cost(k, r)
            for j, o in enumerate(r):
                saving[o] = (whole - p.route_cost(k, r[:j] + r[j + 1:])) * rng.uniform(0.7, 1.3)
        removed = set(sorted(saving, key=saving.get, reverse=True)[:count])
    for k, r in routes.items():
        routes[k] = [o for o in r if o not in removed]
    return removed


def _repair(p: Problem, routes: Routes, pool: list[int], insertion, noise: float, rng: Random) -> None:
    """Regret-2 insertion: place first the order that would lose most by waiting."""
    options = {o: {k: insertion(k, r, o) for k, r in routes.items()} for o in pool}
    weight = {o: 1 + rng.uniform(-noise, noise) for o in pool}
    while options:
        pick, pick_regret = None, -inf
        for o, by_truck in options.items():
            ranked = sorted((c, k) for k, (c, _) in by_truck.items())
            cheapest, k = ranked[0]
            if cheapest >= p.outsource[o] * weight[o]:
                continue
            fallback = min(p.outsource[o], ranked[1][0] if len(ranked) > 1 else inf)
            regret = (fallback - cheapest) * weight[o]
            if regret > pick_regret:
                pick, pick_regret = (o, k), regret
        if pick is None:
            return
        o, k = pick
        routes[k].insert(options.pop(o)[k][1], o)
        for other, by_truck in options.items():
            by_truck[k] = insertion(k, routes[k], other)
