import pytest
from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


@pytest.fixture(scope="module")
def inst():
    r = client.post("/api/instance", json={"day": "synthetic-1", "scenario": "few_trucks"})
    assert r.status_code == 200
    data = r.json()
    data["orders"] = data["orders"][:10]
    return data


def test_health_and_options():
    assert client.get("/api/health").json() == {"status": "ok"}
    o = client.get("/api/options").json()
    assert len(o["strategies"]) == 5 and len(o["scenarios"]) == 5 and o["days"]


def test_solve_compares_strategies(inst):
    r = client.post("/api/solve", json={"instance": inst, "strategies": ["nearest", "hungarian", "exact"]})
    assert r.status_code == 200
    plans = r.json()["plans"]
    assert [p["strategy"] for p in plans] == ["nearest", "hungarian", "exact"]
    for p in plans:
        placed = [s["order"] for route in p["routes"] for s in route["stops"]] + p["outsourced"]
        assert sorted(placed) == sorted(o["id"] for o in inst["orders"])
        assert p["metrics"]["violations"] == [] and p["metrics"]["gap_pct"] is not None
        assert set(p["explanations"]) == {o["id"] for o in inst["orders"]}
    assert plans[2]["metrics"]["cost"] <= min(p["metrics"]["cost"] for p in plans) + 0.01


def test_order_added_on_the_map(inst):
    new = {**inst["orders"][0], "id": "NEW-1", "lat": 30.5, "matrix_index": None, "label": "", "drive_min": 0}
    body = {"instance": {**inst, "orders": inst["orders"] + [new]}, "strategies": ["greedy"]}
    assert "NEW-1" in client.post("/api/solve", json=body).json()["plans"][0]["explanations"]


def test_what_if(inst):
    r = client.post("/api/whatif", json={"instance": inst, "change": "breakdown"})
    assert len(r.json()["trucks"]) == len(inst["trucks"]) - 1


@pytest.mark.parametrize("path,body", [
    ("/api/instance", {"day": "../../etc/passwd"}),
    ("/api/instance", {"scenario": "nope"}),
    ("/api/instance", {"trucks": 999}),
])
def test_bad_requests_get_a_readable_message(path, body):
    r = client.post(path, json=body)
    assert r.status_code == 422 and isinstance(r.json()["detail"], str)


def test_bad_instance(inst):
    broken = {**inst, "orders": [{**inst["orders"][0], "volume_l": -1}]}
    r = client.post("/api/solve", json={"instance": broken, "strategies": ["greedy"]})
    assert r.status_code == 422 and "volume must be positive" in r.json()["detail"]
    r = client.post("/api/solve", json={"instance": inst, "strategies": ["magic"]})
    assert r.status_code == 422
