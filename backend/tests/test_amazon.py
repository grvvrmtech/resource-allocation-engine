import json

import pytest

from fleet.amazon import days, iter_routes, load

# Values from the official format guide (MIT-CAVE/rc-cli, templates/data_structures.md)
ROUTE = {
    "RouteID_1a279ac2": {
        "station_code": "DAU1", "date_YYYY_MM_DD": "2018-07-23", "departure_time_utc": "15:36:07",
        "executor_capacity_cm3": 4247527, "route_score": "Medium",
        "stops": {"AA": {"lat": 30.396307, "lng": -97.691442, "type": "Dropoff", "zone_id": "E-20.2H"},
                  "AC": {"lat": 30.399494, "lng": -97.692166, "type": "Dropoff", "zone_id": "E-19.3H"}}},
    "RouteID_1a2bfa66": {
        "station_code": "DLA5", "date_YYYY_MM_DD": "2018-08-07", "departure_time_utc": "16:00:58",
        "executor_capacity_cm3": 3313071, "route_score": "High", "stops": {}},
}


@pytest.fixture
def raw(tmp_path):
    (tmp_path / "route_data.json").write_text(json.dumps(ROUTE))
    # NaN is not valid JSON but Amazon uses it for "no time window"
    (tmp_path / "package_data.json").write_text(json.dumps(
        {r: {"AA": {"PackageID_x": {"time_window": {"start_time_utc": float("nan")}}}} for r in ROUTE}))
    (tmp_path / "travel_times.json").write_text(json.dumps({r: {"AA": {"AA": 0, "AC": 211.5}} for r in ROUTE}))
    return tmp_path


@pytest.mark.parametrize("chunk", [1, 7, 64, 1 << 20])
def test_streaming_matches_plain_json(raw, chunk):
    assert dict(iter_routes(raw / "route_data.json", chunk=chunk)) == ROUTE


def test_only_wanted_routes(raw):
    got = list(iter_routes(raw / "route_data.json", {"RouteID_1a2bfa66"}))
    assert [r for r, _ in got] == ["RouteID_1a2bfa66"]


def test_days_and_load(raw):
    assert days(raw)["DAU1", "2018-07-23"] == ["RouteID_1a279ac2"]
    assert load(raw, ["RouteID_1a279ac2"])["RouteID_1a279ac2"]["travel"]["AA"]["AC"] == 211.5
    with pytest.raises(ValueError, match="missing"):
        load(raw, ["RouteID_nope"])
