import pytest

from fleet.compact import compact_milp
from fleet.problem import Problem
from fleet.scenarios import make_instance
from fleet.strategies import solve
from fleet.validate import validate


@pytest.mark.parametrize("day,scenario", [("synthetic-1", "normal"), ("synthetic-2", "tight_windows"),
                                          ("synthetic-3", "cold_rush")])
def test_two_independent_exact_models_agree(day, scenario):
    p = Problem(make_instance(day, scenario, orders=6, trucks=3))
    arc, route = compact_milp(p), solve(p, "exact")
    assert arc.status == route.status == "optimal"
    assert validate(p, arc).violations == []
    # The arc model charges lateness from service start, the engine from arrival; both are the
    # same whenever ready <= due, which the Order class guarantees
    assert p.plan_cost(arc.routes) == pytest.approx(p.plan_cost(route.routes), abs=0.5)
    assert compact_milp(p, relax=True).lower_bound <= route.lower_bound + 0.5
