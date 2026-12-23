import numpy as np
import pytest

from fleet.blocks import build_day
from fleet.synthetic import synthetic_records
from fleet.travel import fit, shortest_paths


@pytest.fixture(scope="module")
def records():
    return synthetic_records(5, vans=2, stops_mean=60)


@pytest.fixture(scope="module")
def day(records):
    return build_day(records, "d", "synthetic")


def test_nothing_is_lost(records, day):
    packages = [p for r in records.values() for s in r["packages"].values() for p in s.values()]
    litres = sum(np.prod(list(p["dimensions"].values())) / 1000 for p in packages)
    service = sum(p["planned_service_time_seconds"] / 60 for p in packages)
    assert sum(o.packages for o in day.orders) == len(packages)
    assert sum(o.volume_l for o in day.orders) == pytest.approx(litres, abs=1)
    assert sum(o.service_min - o.drive_min for o in day.orders) == pytest.approx(service, abs=1)


def test_detours_are_never_quicker(day):
    t = np.array(day.travel.minutes)
    inside = np.array([0] + [o.drive_min for o in day.orders])
    for j in range(len(t)):
        assert (t <= t[:, j, None] + inside[j] + t[None, j, :] + 1e-3).all()


def test_repair_changes_little_of_the_data(day):
    assert day.stats["shortcuts_repaired"] < 0.1


def test_window_lets_the_whole_block_finish(records, day):
    for o in day.orders:
        if o.close < 1260 and o.due > o.ready:
            assert o.due + o.service_min <= o.close + 0.2


def test_shortest_paths_charges_for_crossing_a_block():
    t = np.array([[0, 1, 10], [1, 0, 1], [10, 1, 0]], float)
    assert shortest_paths(t, np.zeros(3))[0, 2] == 2
    assert shortest_paths(t, np.array([0, 5, 0]))[0, 2] == 7


def test_fit_recovers_a_line():
    x = np.linspace(0, 20, 50)
    assert fit(x, 2 + 1.5 * x) == pytest.approx((2, 1.5))
