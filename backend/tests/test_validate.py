import pytest

from fleet.metrics import metrics
from fleet.models import Plan
from fleet.problem import Problem
from fleet.scenarios import make_instance
from fleet.validate import validate


@pytest.fixture(scope="module")
def p():
    return Problem(make_instance("synthetic-1"))


def test_empty_plan_is_valid_and_fully_outsourced(p):
    r = validate(p, Plan({}))
    assert r.violations == [] and r.cost == pytest.approx(sum(p.outsource))


def test_catches_double_delivery_and_overload(p):
    r = validate(p, Plan({0: list(range(12)), 1: [0]}))
    rules = {v[:2] for v in r.violations}
    assert {"H2", "H4", "H5", "H6"} <= rules
    assert r.satisfaction < 1


def test_catches_missing_capability(p):
    cold = next(i for i, o in enumerate(p.orders) if "reefer" in o.needs)
    dry = next(k for k, t in enumerate(p.trucks) if "reefer" not in t.capabilities)
    assert any(v.startswith("H1") for v in validate(p, Plan({dry: [cold]})).violations)


def test_agrees_with_cost_engine(p):
    routes = {k: [o] for k in range(p.m) for o in [k] if p.route_cost(k, [o]) < float("inf")}
    assert routes
    m = metrics(p, Plan(routes))
    assert m["cost"] == pytest.approx(p.plan_cost(routes), abs=0.01)
    assert m["cost"] == pytest.approx(
        m["activation_cost"] + m["driving_cost"] + m["late_cost"] + m["outsource_cost"], abs=0.05)
