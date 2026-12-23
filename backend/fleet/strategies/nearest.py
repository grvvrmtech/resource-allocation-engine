"""Baseline: first come, nearest truck. How a dispatcher with a phone would do it."""
from math import inf

from ..models import Plan
from ..problem import Problem


def nearest_truck(p: Problem) -> Plan:
    routes: dict[int, list[int]] = {k: [] for k in range(p.m)}
    for o in range(p.n):  # list order stands in for booking order
        best, chosen = inf, None
        for k, route in routes.items():
            away = p.drive[route[-1]][o] if route else p.first[k][o]
            if away < best and p.route_cost(k, route + [o]) < inf:
                best, chosen = away, k
        if chosen is not None:
            routes[chosen].append(o)
    return Plan({k: r for k, r in routes.items() if r})
