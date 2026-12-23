"""FastAPI service. Stateless: each request carries the whole planning day, so there is no
database to keep in step and the service can run as several copies."""
from __future__ import annotations

import os
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from fleet.explain import explain
from fleet.metrics import metrics
from fleet.models import Instance, Plan
from fleet.problem import Problem
from fleet.scenarios import SCENARIOS, day_names, load_day, make_instance
from fleet.strategies import STRATEGIES, solve
from fleet.whatif import WHAT_IFS, apply, simulate

MAX_ORDERS, MAX_TRUCKS = 120, 40
app = FastAPI(title="Resource Allocation Engine", version="1.0")


@app.exception_handler(ValueError)
def bad_value(_: Request, error: ValueError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=422)


@app.exception_handler(RequestValidationError)
def bad_request(_: Request, error: RequestValidationError) -> JSONResponse:
    """One readable sentence instead of Pydantic's nested list."""
    first = error.errors()[0]
    where = " > ".join(str(x) for x in first["loc"] if x != "body")
    return JSONResponse({"detail": f"{where}: {first['msg']}".removeprefix(": ")}, status_code=422)


class InstanceRequest(BaseModel):
    day: str = "synthetic-1"
    scenario: str = "normal"
    trucks: Annotated[int | None, Field(ge=0, le=MAX_TRUCKS)] = None
    seed: Annotated[int, Field(ge=0)] = 0


class SolveRequest(BaseModel):
    instance: Instance
    strategies: Annotated[list[str], Field(min_length=1, max_length=5)]
    time_limit_s: Annotated[float, Field(gt=0, le=120)] = 20


class WhatIfRequest(BaseModel):
    instance: Instance
    change: str


def _check_size(inst: Instance) -> None:
    if len(inst.orders) > MAX_ORDERS or len(inst.trucks) > MAX_TRUCKS:
        raise HTTPException(413, f"Limit is {MAX_ORDERS} orders and {MAX_TRUCKS} trucks per request.")


def _view(p: Problem, plan: Plan) -> dict:
    """Everything the UI needs to draw and explain one plan."""
    routes = []
    for k, r in sorted(plan.routes.items()):
        if not r:
            continue
        t, stops = p.trucks[k], p.schedule(k, r)
        back = stops[-1].leave + p.last[k][r[-1]] * p.cfg.travel_buffer
        routes.append({"truck": t.id, "cost": round(p.route_cost(k, r), 2), "back": round(back, 1),
                       "load_l": round(sum(p.orders[o].volume_l for o in r), 1),
                       "drive_min": round(p.drive_minutes(k, r), 1),
                       "stops": [{"order": p.orders[s.order].id, "arrive": round(s.arrive, 1), "start": round(s.start, 1),
                                  "leave": round(s.leave, 1), "late_min": round(s.late_min, 1)} for s in stops]})
    served = plan.served()
    return {"strategy": plan.strategy, "label": STRATEGIES[plan.strategy].label, "routes": routes,
            "outsourced": [p.orders[o].id for o in range(p.n) if o not in served],
            "metrics": metrics(p, plan), "delays": simulate(p, plan, runs=200),
            "class_prices": plan.class_prices, "trace": plan.trace,
            "explanations": {p.orders[o].id: explain(p, plan, o) for o in range(p.n)}}


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/options")
def options() -> dict:
    return {
        "days": [{"name": n, "source": load_day(n).source, "stats": load_day(n).stats} for n in day_names()],
        "scenarios": [{"name": k, "label": v["label"], "about": v["about"]} for k, v in SCENARIOS.items()],
        "strategies": [{"name": k, "label": s.label, "about": s.about} for k, s in STRATEGIES.items()],
        "what_ifs": [{"name": k, "label": v[0]} for k, v in WHAT_IFS.items()],
        "limits": {"orders": MAX_ORDERS, "trucks": MAX_TRUCKS},
    }


@app.post("/api/instance")
def instance(r: InstanceRequest) -> dict:
    return asdict(make_instance(r.day, r.scenario, trucks=r.trucks, seed=r.seed))


@app.post("/api/whatif")
def whatif(r: WhatIfRequest) -> dict:
    _check_size(r.instance)
    return asdict(apply(r.instance, r.change))


@app.post("/api/solve")
def solve_day(r: SolveRequest) -> dict:
    """Runs in a worker thread (plain def), so a long solve does not block other requests."""
    _check_size(r.instance)
    p, plans = Problem(r.instance), []
    for name in dict.fromkeys(r.strategies):
        plans.append(solve(p, name, **({"time_limit_s": r.time_limit_s} if name == "exact" else {})))
    # The exact method's bound holds for every plan of the same day
    bound = next((x.lower_bound for x in plans if x.lower_bound is not None), None)
    for x in plans:
        x.lower_bound = bound
    return {"plans": [_view(p, x) for x in plans]}


# In Docker the built UI is served from the same address, so no CORS setup is needed
_ui = Path(os.environ.get("UI_DIR", Path(__file__).resolve().parents[2] / "frontend" / "dist"))
if _ui.is_dir():
    app.mount("/", StaticFiles(directory=_ui, html=True), name="ui")
