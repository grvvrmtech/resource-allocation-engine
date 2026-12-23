"""Greedy cheapest insertion: hardest orders first, each placed where it adds least cost."""
from ..models import Plan
from ..problem import Problem
from .common import drop_losing_trucks, placement_cost


def greedy_insertion(p: Problem) -> Plan:
    routes: dict[int, list[int]] = {k: [] for k in range(p.m)}
    # Critical orders first, then those few trucks can carry, then the earliest promise
    options = [sum(p.capable[k][o] for k in range(p.m)) for o in range(p.n)]
    queue = sorted(range(p.n), key=lambda o: (-p.orders[o].priority, options[o], p.orders[o].due, o))
    for o in queue:
        choices = [(*placement_cost(p, k, r, o), k) for k, r in routes.items()]
        if choices and (best := min(choices))[0] < p.outsource[o]:
            _, pos, k = best
            routes[k].insert(pos, o)
    return Plan(drop_losing_trucks(p, routes))
