import pytest

from fleet.explain import explain
from fleet.models import Plan
from fleet.problem import Problem
from fleet.scenarios import make_instance
from fleet.strategies import solve


@pytest.fixture(scope="module")
def p():
    return Problem(make_instance("synthetic-1", "few_trucks", orders=14, trucks=3))


def test_optimal_plan_has_no_missed_single_move(p):
    plan = solve(p, "exact")
    assert plan.status == "optimal"
    for o in range(p.n):
        e = explain(p, plan, o)
        assert len(e["alternatives"]) == p.m - (e["truck"] is not None)
        assert all(a["extra_cost"] >= -0.02 for a in e["alternatives"] if a["possible"])
        assert "missed" not in e["summary"]


def test_reasons_name_the_blocking_constraint(p):
    cold = next(i for i, o in enumerate(p.orders) if "reefer" in o.needs)
    reasons = {a["truck"]: a["reason"] for a in explain(p, Plan({}), cold)["alternatives"]}
    assert reasons["T01"] == "has no refrigeration"


def test_missed_saving_is_admitted(p):
    good = solve(p, "exact")
    k, route = next((k, r) for k, r in good.routes.items() if len(r) > 2)
    dropped = Plan({**good.routes, k: route[1:]})
    assert "missed a saving" in explain(p, dropped, route[0])["summary"]
