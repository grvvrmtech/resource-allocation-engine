from itertools import permutations
from math import inf

import pytest

from fleet.problem import Problem
from fleet.scenarios import make_instance
from fleet.strategies import solve
from fleet.strategies.pricing import ClassPricer


def test_pricer_matches_brute_force():
    """Every feasible route of up to 3 orders, priced by hand."""
    inst = make_instance("synthetic-1", "tight_windows", orders=8, trucks=1)
    inst.trucks[0].max_stops = 3
    p = Problem(inst)
    prices = [0.9 * x for x in p.outsource]
    best = {}
    for size in (1, 2, 3):
        for route in permutations(range(p.n), size):
            rc = p.route_cost(0, list(route)) - sum(prices[o] for o in route) + 50
            if rc < -1e-6:
                key = frozenset(route)
                best[key] = min(best.get(key, inf), rc)
    got = ClassPricer(p, 0, 0).generate(prices, -50.0, all_sets=True)
    assert {frozenset(c.route): pytest.approx(rc) for rc, c in got} == best
    quick = ClassPricer(p, 0, 0).generate(prices, -50.0)
    assert quick[0][0] == pytest.approx(min(best.values()))


@pytest.mark.parametrize("scenario", ["normal", "few_trucks", "tight_windows"])
def test_optimal_and_bound_below_every_heuristic(scenario):
    p = Problem(make_instance("synthetic-2", scenario, orders=12, trucks=4))
    plan = solve(p, "exact")
    assert plan.status == "optimal"
    for name in ("nearest", "greedy", "hungarian", "lns"):
        assert plan.lower_bound <= p.plan_cost(solve(p, name).routes) + 0.01


def test_single_drop_agrees_with_hungarian():
    p = Problem(make_instance("synthetic-3", "single_drop"))
    assert p.plan_cost(solve(p, "exact").routes) == pytest.approx(p.plan_cost(solve(p, "hungarian").routes))


def test_out_of_time_still_returns_a_valid_plan():
    p = Problem(make_instance("synthetic-1"))
    plan = solve(p, "exact", time_limit_s=0.0)
    assert plan.status != "optimal" and p.plan_cost(plan.routes) < sum(p.outsource)


def test_time_limit_is_respected():
    from time import perf_counter

    from fleet.blocks import build_day
    from fleet.scenarios import from_day
    from fleet.strategies.exact import exact
    from fleet.synthetic import synthetic_records

    p = Problem(from_day(build_day(synthetic_records(11, vans=6), "big", "synthetic"), "normal", trucks=16))
    solve(p, "lns")  # the search inside the exact method is not interruptible, so allow for it
    start = perf_counter()
    solve(p, "lns")
    search = perf_counter() - start
    start = perf_counter()
    plan = exact(p, time_limit_s=search + 5)
    assert perf_counter() - start < 2 * search + 5 + 8
    assert p.plan_cost(plan.routes) < sum(p.outsource)
