"""Strategy registry. Each strategy is a function Problem -> Plan."""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from ..models import Plan
from ..problem import Problem
from .exact import exact
from .greedy import greedy_insertion
from .hungarian import hungarian_rounds
from .lns import large_neighbourhood_search
from .nearest import nearest_truck


@dataclass(frozen=True)
class Strategy:
    run: Callable[..., Plan]
    label: str
    about: str


STRATEGIES: dict[str, Strategy] = {
    "nearest": Strategy(nearest_truck, "Nearest truck",
                        "Takes orders as booked and gives each to the closest truck that can still fit it."),
    "greedy": Strategy(greedy_insertion, "Greedy insertion",
                       "Places the hardest orders first, each where it adds the least cost. Never reconsiders."),
    "hungarian": Strategy(hungarian_rounds, "Hungarian rounds",
                          "Finds the best one-order-per-truck matching, then repeats with the orders left over."),
    "lns": Strategy(large_neighbourhood_search, "Neighbourhood search",
                    "Improves a greedy plan by repeatedly removing some orders and rebuilding around them."),
    "exact": Strategy(exact, "Exact (column generation)",
                      "Builds the best possible routes and proves how close the plan is to optimal."),
}


def solve(p: Problem, strategy: str, **options) -> Plan:
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy '{strategy}'")
    start = time.perf_counter()
    plan = STRATEGIES[strategy].run(p, **options)
    plan.strategy, plan.runtime_s = strategy, time.perf_counter() - start
    return plan
