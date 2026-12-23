"""Hungarian assignment in rounds.

Each round solves an optimal one-order-per-truck matching (Kuhn-Munkres, via SciPy) on
the cost of inserting each order into each truck's current route, then repeats.
Every round is optimal; the sequence of rounds is not.
"""
from math import inf

import numpy as np
from scipy.optimize import linear_sum_assignment

from ..models import Plan
from ..problem import Problem
from .common import drop_losing_trucks, placement_cost


def hungarian_rounds(p: Problem) -> Plan:
    routes: dict[int, list[int]] = {k: [] for k in range(p.m)}
    left, rounds = list(range(p.n)), 0
    while left and routes:
        # Saving versus outsourcing. The extra columns let a truck sit a round out at zero.
        gain = np.zeros((p.m, len(left) + p.m))
        where = {}
        for k, route in routes.items():
            for j, o in enumerate(left):
                cost, pos = placement_cost(p, k, route, o)
                gain[k, j] = -1e9 if cost == inf else p.outsource[o] - cost
                where[k, j] = pos
        rows, cols = linear_sum_assignment(gain, maximize=True)
        chosen = [(k, j) for k, j in zip(rows, cols) if j < len(left) and gain[k, j] > 0]
        if not chosen:
            break
        for k, j in chosen:
            routes[int(k)].insert(where[k, j], left[j])
        taken = {j for _, j in chosen}
        left = [o for j, o in enumerate(left) if j not in taken]
        rounds += 1
    return Plan(drop_losing_trucks(p, routes), trace={"rounds": rounds})
