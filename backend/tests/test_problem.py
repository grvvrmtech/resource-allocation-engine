from math import inf

import pytest

from fleet.models import Config, Instance, Order, Travel, Truck
from fleet.problem import Problem
from fleet.scenarios import SCENARIOS, make_instance

DEPOT = (30.45, -97.65)


def truck(**kw):
    base = dict(id="T1", lat=30.45, lon=-97.65, capacity_l=1000, shift_start=480, shift_end=1080,
                fixed_cost=1000, cost_per_min=5)
    return Truck(**{**base, **kw})


def order(**kw):
    base = dict(id="O1", lat=30.50, lon=-97.65, volume_l=100, ready=480, due=900, close=1000, service_min=20)
    return Order(**{**base, **kw})


def problem(t, *orders, **cfg):
    return Problem(Instance([t], list(orders), DEPOT, Travel(), Config(**cfg)))


def cost(t, *orders, **cfg):
    return problem(t, *orders, **cfg).route_cost(0, list(range(len(orders))))


def test_cost_is_activation_plus_all_driving():
    p = problem(truck(), order(drive_min=6))
    assert p.route_cost(0, [0]) == pytest.approx(1000 + 5 * (p.first[0][0] + 6 + p.last[0][0]))
    assert p.route_cost(0, []) == 0


@pytest.mark.parametrize("t,o,rule", [
    (truck(), order(needs=["reefer"]), "H1 capability"),
    (truck(capacity_l=99), order(), "H2 capacity"),
    (truck(), order(due=485, close=490), "H3 window"),
    (truck(shift_end=520), order(), "H4 shift"),
])
def test_each_hard_constraint_rejects(t, o, rule):
    assert cost(t, o) == inf, rule


def test_h5_stop_limit():
    assert cost(truck(max_stops=1), order(), order(id="O2")) == inf
    assert cost(truck(max_stops=2), order(), order(id="O2")) < inf


def test_lateness_is_priced_by_priority():
    on_time = cost(truck(), order())
    late1 = cost(truck(), order(due=490)) - on_time
    assert late1 > 0
    assert cost(truck(), order(due=490, priority=3)) - on_time == pytest.approx(2.5 * late1)


def test_early_truck_waits():
    stop = problem(truck(), order(ready=800)).schedule(0, [0])[0]
    assert stop.arrive < 800 and stop.start == 800


def test_buffer_slows_the_schedule_but_not_the_bill():
    a, b = problem(truck(), order()), problem(truck(), order(), travel_buffer=1.5)
    assert b.schedule(0, [0])[0].arrive > a.schedule(0, [0])[0].arrive
    assert b.route_cost(0, [0]) == pytest.approx(a.route_cost(0, [0]))


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_dropping_a_stop_never_costs_more(scenario):
    """The exact solver's cover constraint depends on this."""
    p = Problem(make_instance("synthetic-2", scenario))
    checked = 0
    for k in range(p.m):
        for a in range(p.n):
            for b in range(p.n):
                c = (a + b + 1) % p.n
                if len({a, b, c}) == 3 and (full := p.route_cost(k, [a, b, c])) < inf:
                    checked += 1
                    for part in ([a, b], [a, c], [b, c]):
                        assert p.route_cost(k, part) <= full + 1e-3
    assert checked or scenario == "single_drop"


def test_bad_input_is_refused():
    for bad in (dict(ready=950), dict(volume_l=0), dict(drive_min=99), dict(priority=4)):
        with pytest.raises(ValueError):
            order(**bad)
    with pytest.raises(ValueError):
        Instance([truck(), truck()], [], DEPOT)


def test_scenarios_are_reproducible():
    assert make_instance("synthetic-1", "normal", seed=1) == make_instance("synthetic-1", "normal", seed=1)
    assert make_instance("synthetic-1", "normal", seed=1) != make_instance("synthetic-1", "normal", seed=2)
    with pytest.raises(ValueError):
        make_instance("../secrets")
