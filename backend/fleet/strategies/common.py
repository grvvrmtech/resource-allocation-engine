"""Shared by the constructive strategies."""
from math import inf

from ..problem import Problem


def placement_cost(p: Problem, k: int, route: list[int], o: int) -> tuple[float, int]:
    """Cost used to *decide* a placement, and its position.

    Opening a truck pays for activation and the trips to and from the yard. Charging all
    of that to the first order makes every new truck look worse than outsourcing, so it is
    spread over the orders the truck would typically carry.
    """
    cost, pos = p.best_insertion(k, route, o)
    if route or cost == inf:
        return cost, pos
    typical = sum(x.volume_l for x in p.orders) / p.n
    carries = max(1, min(p.trucks[k].max_stops, int(p.trucks[k].capacity_l / typical)))
    return cost / carries, pos


def drop_losing_trucks(p: Problem, routes: dict[int, list[int]]) -> dict[int, list[int]]:
    """Undo trucks that never filled up enough to beat outsourcing their orders."""
    return {k: r for k, r in routes.items() if r and p.route_cost(k, r) < sum(p.outsource[o] for o in r)}
