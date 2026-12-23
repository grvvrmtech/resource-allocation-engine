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
