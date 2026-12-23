import pytest

from fleet.metrics import metrics
from fleet.problem import Problem
from fleet.scenarios import make_instance
from fleet.strategies import solve
from fleet.whatif import WHAT_IFS, apply, simulate


@pytest.fixture(scope="module")
def inst():
    return make_instance("synthetic-2", "tight_windows", orders=12, trucks=4)


def optimum(inst):
    plan = solve(Problem(inst), "exact")
    assert plan.status == "optimal"
    return plan.lower_bound


def test_costs_move_in_the_right_direction(inst):
    base = optimum(inst)
    for change in ("extra_reefer", "overtime", "bigger_vans"):
        assert optimum(apply(inst, change)) <= base + 0.02, change
    for change in ("breakdown", "shorter_shift", "tighter_windows"):
        assert optimum(apply(inst, change)) >= base - 0.02, change


def test_original_is_untouched(inst):
    before = repr(inst)
    for change in WHAT_IFS:
        apply(inst, change)
    assert repr(inst) == before


def test_no_randomness_reproduces_the_plan(inst):
    p = Problem(inst)
    plan = solve(p, "greedy")
    sim, m = simulate(p, plan, runs=3, sd=0.0), metrics(p, plan)
    assert sim["mean_cost"] == pytest.approx(m["cost"], abs=0.05)
    assert sim["failed_pct"] == 0 and sim["on_time_pct"] == pytest.approx(m["on_time_pct"], abs=0.06)


def test_slower_travel_hurts(inst):
    p = Problem(inst)
    plan = solve(p, "greedy")
    assert simulate(p, plan, mean=1.5)["mean_cost"] > simulate(p, plan)["mean_cost"]
