"""All experiments. Writes CSVs to results/ and logs runs to MLflow.

    python experiments/run.py              # everything (about an hour on 2 cores)
    python experiments/run.py benchmark    # one of: benchmark sensitivity shadow whatif
                                           #   robustness scaling formulation travel amazon
    mlflow ui --backend-store-uri sqlite:///mlflow.db

Uses the Amazon days in data/processed; falls back to synthetic days if there are none.
"""
from __future__ import annotations

import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import numpy as np  # noqa: E402

from fleet.amazon import days, load  # noqa: E402
from fleet.blocks import _read_stops, build_day  # noqa: E402
from fleet.compact import compact_milp  # noqa: E402
from fleet.metrics import metrics  # noqa: E402
from fleet.models import Config, Truck  # noqa: E402
from fleet.problem import Problem  # noqa: E402
from fleet.scenarios import SYNTHETIC_DAYS, day_names, from_day, load_day, make_instance  # noqa: E402
from fleet.strategies import STRATEGIES, solve  # noqa: E402
from fleet.synthetic import synthetic_records  # noqa: E402
from fleet.travel import fit, km  # noqa: E402
from fleet.whatif import WHAT_IFS, apply, simulate  # noqa: E402

RESULTS = ROOT / "results"
REAL = [d for d in day_names() if d not in SYNTHETIC_DAYS]
DAYS = REAL or SYNTHETIC_DAYS
ONE_PER_METRO = list({d[:3]: d for d in reversed(DAYS)}.values())[::-1] if REAL else DAYS
WORKERS = 2


def pmap(fn, jobs):
    with ProcessPoolExecutor(WORKERS) as pool:
        return list(pool.map(fn, *zip(*jobs)))


def save(name: str, rows: list[dict]) -> None:
    RESULTS.mkdir(exist_ok=True)
    with open(RESULTS / f"{name}.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"saved results/{name}.csv ({len(rows)} rows)", flush=True)


def log(experiment: str, run: str, params: dict, values: dict, artifact: str | None = None) -> None:
    import mlflow

    mlflow.set_tracking_uri(f"sqlite:///{ROOT / 'mlflow.db'}")
    if mlflow.get_experiment_by_name(experiment) is None:
        mlflow.create_experiment(experiment, artifact_location=(ROOT / "mlruns").as_uri())
    mlflow.set_experiment(experiment)
    with mlflow.start_run(run_name=run):
        mlflow.log_params(params)
        mlflow.log_metrics({k: float(v) for k, v in values.items() if v is not None})
        if artifact:
            mlflow.log_artifact(str(RESULTS / f"{artifact}.csv"))


# ---- 1. algorithms against each other -------------------------------------------------
def _bench(day: str, scenario: str) -> list[dict]:
    p = Problem(make_instance(day, scenario))
    rows = []
    for name in STRATEGIES:
        m = metrics(p, solve(p, name, **({"time_limit_s": 90} if name == "exact" else {})))
        rows.append({"day": day, "scenario": scenario, "strategy": name} | {k: v for k, v in m.items() if k != "violations"})
    bound, base = rows[-1]["lower_bound"], rows[0]["cost"]
    for r in rows:
        r["lower_bound"] = bound
        r["gap_pct"] = round(max(0.0, 100 * (r["cost"] - bound) / bound), 3) if bound else None
        r["saving_vs_nearest_pct"] = round(100 * (1 - r["cost"] / base), 2)
    print(day, scenario, {r["strategy"]: r["cost"] for r in rows}, rows[-1]["status"], flush=True)
    return rows


def benchmark() -> None:
    scenarios = ["normal", "few_trucks", "cold_rush", "tight_windows", "single_drop"]
    rows = [r for group in pmap(_bench, [(d, s) for s in scenarios for d in DAYS]) for r in group]
    save("benchmark", rows)
    summary = []
    for s in scenarios:
        for name in STRATEGIES:
            g = [r for r in rows if r["scenario"] == s and r["strategy"] == name]
            values = {"mean_cost": round(mean(r["cost"] for r in g), 0),
                      "gap_pct": round(mean(r["gap_pct"] for r in g), 2),
                      "worst_gap_pct": round(max(r["gap_pct"] for r in g), 2),
                      "saving_vs_nearest_pct": round(100 * (1 - sum(r["cost"] for r in g) / sum(
                          r["cost"] for r in rows if r["scenario"] == s and r["strategy"] == "nearest")), 1),
                      "outsourced": round(mean(r["outsourced"] for r in g), 1),
                      "trucks_used": round(mean(r["trucks_used"] for r in g), 1),
                      "on_time_pct": round(mean(r["on_time_pct"] for r in g), 1),
                      "drive_hours": round(mean(r["drive_hours"] for r in g), 1),
                      "constraint_satisfaction_pct": min(r["constraint_satisfaction_pct"] for r in g),
                      "median_runtime_s": round(median(r["runtime_s"] for r in g), 3),
                      "proven_optimal": sum(r["status"] == "optimal" for r in g)}
            summary.append({"scenario": s, "strategy": name, "days": len(g)} | values)
    save("benchmark_summary", summary)
    for r in summary:
        log("benchmark", f"{r['scenario']}/{r['strategy']}",
            {"scenario": r["scenario"], "strategy": r["strategy"], "days": r["days"], "source": "amazon" if REAL else "synthetic"},
            {k: v for k, v in r.items() if k not in ("scenario", "strategy", "days")}, "benchmark")


# ---- 2. how the optimum responds to inputs --------------------------------------------
LEVELS = {"drive_cost": [0.5, 0.8, 1.0, 1.25, 1.5, 2.0], "outsource_price": [0.5, 0.75, 1.0, 1.25, 1.5, 2.0],
          "truck_capacity": [0.7, 0.85, 1.0, 1.15, 1.3], "late_price": [0.0, 0.5, 1.0, 2.0, 4.0]}


def _sensitivity(day: str, param: str, level: float) -> dict:
    c = Config()
    if param == "drive_cost":
        c = replace(c, drive_cost_factor=level)
    elif param == "outsource_price":
        c = replace(c, outsource_base=c.outsource_base * level, outsource_per_stop=c.outsource_per_stop * level,
                    outsource_per_l=c.outsource_per_l * level)
    elif param == "late_price":
        c = replace(c, late_per_min=c.late_per_min * level)
    inst = make_instance(day, "tight_windows" if param == "late_price" else "few_trucks", config=c)
    if param == "truck_capacity":
        for t in inst.trucks:
            t.capacity_l *= level
    p = Problem(inst)
    m = metrics(p, solve(p, "exact", time_limit_s=60))
    return {"day": day, "param": param, "level": level} | {
        k: m[k] for k in ("cost", "outsourced", "trucks_used", "drive_hours", "late_cost", "volume_fill_pct", "gap_pct", "status")}


def sensitivity() -> None:
    rows = pmap(_sensitivity, [(d, k, v) for k, vs in LEVELS.items() for v in vs for d in ONE_PER_METRO])
    save("sensitivity", rows)
    summary = []
    for k, vs in LEVELS.items():
        base = mean(r["cost"] for r in rows if r["param"] == k and r["level"] == 1.0)
        for v in vs:
            g = [r for r in rows if r["param"] == k and r["level"] == v]
            values = {"cost": round(mean(r["cost"] for r in g)), "cost_change_pct": round(100 * (mean(r["cost"] for r in g) / base - 1), 1)}
            values |= {c: round(mean(r[c] for r in g), 1) for c in ("outsourced", "trucks_used", "drive_hours", "late_cost", "volume_fill_pct")}
            summary.append({"param": k, "level": v} | values)
            log("sensitivity", f"{k}={v}", {"param": k, "level": v}, values)
    save("sensitivity_summary", summary)


# ---- 3. shadow prices, checked against really re-solving --------------------------------
def _shadow(day: str) -> list[dict]:
    inst = make_instance(day, "few_trucks")
    p = Problem(inst)
    plan = solve(p, "exact", time_limit_s=90)
    if plan.order_prices is None or plan.status != "optimal":
        return []
    base, rows = p.plan_cost(plan.routes), []
    for c in plan.class_prices:
        more = make_instance(day, "few_trucks")
        source = next(t for t in more.trucks if t.id == c["trucks"][0])
        more.trucks.append(replace(source, id="EXTRA"))
        q = Problem(more)
        plan2 = solve(q, "exact", time_limit_s=90)
        rows.append({"day": day, "what": "one more truck", "item": f"{c['kind']} ({c['yard']})", "shadow_price": c["price"],
                     "actual_change": round(base - q.plan_cost(plan2.routes), 2), "resolved": plan2.status})
    prices = sorted(plan.order_prices.items(), key=lambda x: -x[1])
    for o, price in prices[:3] + prices[-3:]:
        less = make_instance(day, "few_trucks")
        order = less.orders.pop(o)
        q = Problem(less)
        plan2 = solve(q, "exact", time_limit_s=90)
        rows.append({"day": day, "what": "one order fewer", "item": f"{order.id} {'/'.join(order.needs) or 'no needs'} p{order.priority}",
                     "shadow_price": round(price, 2), "actual_change": round(base - q.plan_cost(plan2.routes), 2), "resolved": plan2.status})
    return rows


def shadow() -> None:
    rows = [r for g in pmap(_shadow, [(d,) for d in ONE_PER_METRO]) for r in g]
    save("shadow_prices", rows)
    ok = [r for r in rows if r["resolved"] == "optimal"]
    a, b = np.array([r["shadow_price"] for r in ok]), np.array([r["actual_change"] for r in ok])
    log("shadow_prices", "duals vs re-solve", {"cases": len(ok)},
        {"correlation": float(np.corrcoef(a, b)[0, 1]), "mean_abs_error": float(np.abs(a - b).mean())}, "shadow_prices")


# ---- 4. what-if -------------------------------------------------------------------------
def _whatif(day: str, change: str) -> dict:
    inst = make_instance(day, "cold_rush")
    p = Problem(inst if change == "today" else apply(inst, change))
    m = metrics(p, solve(p, "exact", time_limit_s=60))
    return {"day": day, "change": change} | {k: m[k] for k in ("cost", "outsourced", "trucks_used", "on_time_pct", "gap_pct", "status")}


def whatif() -> None:
    changes = ["today", *WHAT_IFS]
    rows = pmap(_whatif, [(d, c) for c in changes for d in ONE_PER_METRO])
    save("whatif", rows)
    base = mean(r["cost"] for r in rows if r["change"] == "today")
    summary = []
    for c in changes:
        g = [r for r in rows if r["change"] == c]
        values = {"cost": round(mean(r["cost"] for r in g)), "change": round(mean(r["cost"] for r in g) - base),
                  "change_pct": round(100 * (mean(r["cost"] for r in g) / base - 1), 1),
                  "outsourced": round(mean(r["outsourced"] for r in g), 1), "worst_gap_pct": max(r["gap_pct"] for r in g)}
        summary.append({"what_if": c} | values)
        log("whatif", c, {"what_if": c}, values)
    save("whatif_summary", summary)


# ---- 5. do plans survive real traffic? --------------------------------------------------
def _robust(day: str, scenario: str, strategy: str, buffer: float, traffic: float) -> dict:
    p = Problem(make_instance(day, scenario, config=Config(travel_buffer=buffer)))
    plan = solve(p, strategy, **({"time_limit_s": 60} if strategy == "exact" else {}))
    return {"day": day, "scenario": scenario, "strategy": strategy, "buffer": buffer, "traffic": traffic,
            "planned_cost": round(p.plan_cost(plan.routes), 2)} | simulate(p, plan, runs=500, mean=traffic, seed=1)


def robustness() -> None:
    cases = [(s, 1.0) for s in ("nearest", "greedy", "lns", "exact")] + [("exact", 1.15), ("exact", 1.3)]
    rows = pmap(_robust, [(d, "tight_windows", s, b, t) for t in (1.0, 1.2) for s, b in cases for d in ONE_PER_METRO])
    save("robustness", rows)
    summary = []
    for t in (1.0, 1.2):
        for s, b in cases:
            g = [r for r in rows if (r["strategy"], r["buffer"], r["traffic"]) == (s, b, t)]
            values = {k: round(mean(r[k] for r in g), 1) for k in
                      ("planned_cost", "mean_cost", "p95_cost", "on_time_pct", "failed_pct", "overtime_pct")}
            summary.append({"traffic": t, "strategy": s, "buffer": b} | values)
            log("robustness", f"{s} buffer={b} traffic={t}", {"strategy": s, "buffer": b, "traffic": t}, values)
    save("robustness_summary", summary)


# ---- 6. runtime as the day grows -------------------------------------------------------
def _scale(vans: int, seed: int) -> list[dict]:
    day = build_day(synthetic_records(seed, vans=vans), f"size-{vans}-{seed}", "synthetic")
    p = Problem(from_day(day, "tight_windows", trucks=round(vans * 8 / 3)))
    rows = []
    for name in ("greedy", "hungarian", "lns", "exact"):
        options = {"time_limit_s": 180} if name == "exact" else {}
        m = metrics(p, solve(p, name, **options))
        rows.append({"vans": vans, "seed": seed, "orders": p.n, "trucks": p.m, "strategy": name,
                     "cost": m["cost"], "runtime_s": m["runtime_s"], "status": m["status"], "lower_bound": m["lower_bound"]})
    for r in rows:
        bound = rows[-1]["lower_bound"]
        r["gap_pct"] = round(100 * (r["cost"] / bound - 1), 2) if bound else None
    print("size", p.n, [(r["strategy"], r["runtime_s"], r["gap_pct"]) for r in rows], flush=True)
    return rows


def scaling() -> None:
    rows = [r for g in pmap(_scale, [(v, s) for v in (1, 2, 3, 4, 6, 9) for s in (11, 12, 13)]) for r in g]
    save("scaling", rows)
    for r in rows:
        log("scaling", f"{r['orders']} orders/{r['strategy']}", {k: r[k] for k in ("orders", "trucks", "strategy", "status")},
            {"runtime_s": r["runtime_s"], "cost": r["cost"], "gap_pct": r["gap_pct"]})


# ---- 7. two exact formulations -----------------------------------------------------------
def _formulation(day: str, orders: int) -> dict:
    p = Problem(make_instance(day, "normal", orders=orders, trucks=3))
    route, relaxed, arc = solve(p, "exact"), compact_milp(p, relax=True), compact_milp(p, time_limit_s=120)
    best = p.plan_cost(route.routes)
    root = route.trace.get("lp_value", best)
    return {"day": day, "orders": orders, "optimal_cost": round(best, 2), "arc_cost": round(p.plan_cost(arc.routes), 2),
            "arc_status": arc.status, "arc_lp_gap_pct": round(100 * (1 - relaxed.lower_bound / best), 2),
            "route_lp_gap_pct": round(100 * (1 - root / best), 2), "arc_runtime_s": round(arc.runtime_s, 2),
            "route_runtime_s": round(route.runtime_s, 2)}


def formulation() -> None:
    rows = pmap(_formulation, [(d, n) for n in (4, 6, 8) for d in ONE_PER_METRO])
    save("formulation", rows)
    for n in (4, 6, 8):
        g = [r for r in rows if r["orders"] == n]
        for f in ("arc", "route"):
            log("formulation", f"{f} {n} orders", {"formulation": f, "orders": n},
                {"lp_gap_pct": mean(r[f"{f}_lp_gap_pct"] for r in g), "runtime_s": mean(r[f"{f}_runtime_s"] for r in g)})


# ---- 8. how good is the travel-time estimate between vans? --------------------------------
def travel() -> None:
    """Fit on two vans of a day, predict the third: the situation the estimate is used in."""
    sample = ROOT / "data" / "raw" / "sample"
    if not (sample / "route_data.json").exists():
        print("travel: skipped, needs data/raw/sample")
        return
    rows = []
    for (station, date), ids in sorted(days(sample).items()):
        pairs = {}
        for r, rec in load(sample, ids).items():
            sid, depot, stops = _read_stops(rec)
            pos = {s.id: s.pos for s in stops} | {sid: depot}
            pairs[r] = np.array([(km(pos[a], pos[b]), rec["travel"][a][b] / 60) for a in pos for b in pos if a != b])
        for held in ids:
            train = np.vstack([v for k, v in pairs.items() if k != held])
            base, slope = fit(train[:, 0], train[:, 1])
            d, t = pairs[held].T
            err = base + slope * d - t
            rows.append({"day": f"{station}-{date}", "held_out_van": held, "pairs": len(t), "mean_minutes": round(t.mean(), 2),
                         "mae_minutes": round(np.abs(err).mean(), 2), "bias_minutes": round(err.mean(), 2),
                         "mape_pct": round(100 * np.abs(err).sum() / t.sum(), 1)})
    save("travel_estimate", rows)
    log("travel", "leave one van out", {"vans": len(rows)}, {k: mean(r[k] for r in rows) for k in ("mae_minutes", "bias_minutes", "mape_pct")})


# ---- 9. against the way Amazon split the work ---------------------------------------------
def _amazon(day: str) -> dict:
    """Same three vans, same blocks. Only which van takes which block may change."""
    d = load_day(day)
    vans = [Truck(f"A{i}", *d.depot, capacity_l=4247.5, shift_start=480, shift_end=1200, fixed_cost=0.0,
                  cost_per_min=1.0, max_stops=16, capabilities=["reefer", "liftgate"]) for i in range(3)]
    config = Config(outsource_base=1e5)

    def driving(orders, trucks) -> tuple[float, int]:
        inst = from_day(d, "normal", trucks=0, config=config)
        inst.trucks, inst.orders = trucks, orders
        p = Problem(inst)
        plan = solve(p, "lns")
        return sum(p.drive_minutes(k, r) for k, r in plan.routes.items()), p.n - len(plan.served())

    groups: dict[str, list] = {}
    for o in d.orders:
        groups.setdefault(o.van, []).append(o)
    parts = [driving(g, vans[:1]) for g in groups.values()]
    ours, missed = driving(d.orders, vans)
    theirs = sum(x for x, _ in parts)
    return {"day": day, "blocks": len(d.orders), "amazon_split_minutes": round(theirs, 1), "our_split_minutes": round(ours, 1),
            "change_pct": round(100 * (ours / theirs - 1), 1), "undelivered": missed + sum(m for _, m in parts)}


def amazon() -> None:
    if not REAL:
        print("amazon: skipped, needs the Amazon days")
        return
    rows = pmap(_amazon, [(d,) for d in DAYS])
    save("amazon_split", rows)
    log("amazon_split", "same vans, free assignment", {"days": len(rows)}, {"change_pct": mean(r["change_pct"] for r in rows)})


ALL = {f.__name__: f for f in (travel, amazon, formulation, shadow, robustness, whatif, sensitivity, benchmark, scaling)}

if __name__ == "__main__":
    for name in sys.argv[1:] or ALL:
        print(f"== {name}", flush=True)
        ALL[name]()
