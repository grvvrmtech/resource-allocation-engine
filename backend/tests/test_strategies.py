import pytest

from fleet.problem import Problem
from fleet.scenarios import SCENARIOS, make_instance
from fleet.strategies import STRATEGIES, solve
from fleet.validate import validate


@pytest.fixture(scope="module", params=SCENARIOS)
def p(request):
    return Problem(make_instance("synthetic-1", request.param, orders=14))


@pytest.mark.parametrize("name", STRATEGIES)
def test_every_plan_obeys_every_hard_constraint(p, name):
    plan = solve(p, name)
    report = validate(p, plan)
    assert report.violations == []
    assert report.cost == pytest.approx(p.plan_cost(plan.routes), abs=0.01)


@pytest.mark.parametrize("name", STRATEGIES)
def test_reproducible(p, name):
    assert solve(p, name).routes == solve(p, name).routes


@pytest.mark.parametrize("name", STRATEGIES)
def test_edge_cases(name):
    none = Problem(make_instance("synthetic-1", orders=0))
    assert solve(none, name).routes == {}
    no_trucks = Problem(make_instance("synthetic-1", orders=5, trucks=0))
    assert solve(no_trucks, name).routes == {}


def test_hungarian_is_optimal_with_one_drop_per_truck():
    """Checked against brute force over every possible matching."""
    from itertools import permutations

    p = Problem(make_instance("synthetic-1", "single_drop", trucks=4, orders=5))
    slots = [*range(p.n), *[None] * p.m]
    best = min(p.plan_cost({k: [o] for k, o in enumerate(pick) if o is not None})
               for pick in set(permutations(slots, p.m)))
    assert p.plan_cost(solve(p, "hungarian").routes) == pytest.approx(best)


def test_search_never_ends_worse_than_its_start(p):
    simple = min(p.plan_cost(solve(p, s).routes) for s in ("greedy", "hungarian"))
    assert p.plan_cost(solve(p, "lns", iterations=100).routes) <= simple + 1e-6
