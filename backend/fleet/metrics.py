"""Plan metrics shown in the UI and logged in experiments."""
from __future__ import annotations

from .models import Plan
from .problem import Problem
from .validate import validate


def metrics(p: Problem, plan: Plan) -> dict:
    report = validate(p, plan)
    used = {k: r for k, r in plan.routes.items() if r}
    served = plan.served()
    stops = [s for k, r in used.items() for s in p.schedule(k, r)]
    drive = sum(p.drive_minutes(k, r) for k, r in used.items())
    activation = sum(p.trucks[k].fixed_cost for k in used)
    driving_cost = sum(p.drive_minutes(k, r) * p.rate[k] for k, r in used.items())
    late_cost = sum(s.late_min * p.late_rate[s.order] for s in stops)
    outsourced = sum(p.outsource[o] for o in range(p.n) if o not in served)
    lb = plan.lower_bound
    return {
        "cost": round(report.cost, 2),
        "activation_cost": round(activation, 2), "driving_cost": round(driving_cost, 2),
        "late_cost": round(late_cost, 2), "outsource_cost": round(outsourced, 2),
        "orders": p.n, "served": len(served), "outsourced": p.n - len(served),
        "on_time_pct": round(100 * sum(s.late_min <= 1e-6 for s in stops) / max(1, len(stops)), 1),
        "trucks_used": len(used), "drive_hours": round(drive / 60, 2),
        "volume_fill_pct": round(100 * sum(p.orders[o].volume_l for o in served)
                                 / max(1.0, sum(p.trucks[k].capacity_l for k in used)), 1),
        "constraints_checked": report.checks,
        "constraint_satisfaction_pct": round(100 * report.satisfaction, 2),
        "violations": report.violations,
        "lower_bound": None if lb is None else round(lb, 2),
        "gap_pct": None if not lb else round(max(0.0, 100 * (report.cost - lb) / lb), 3),
        "status": plan.status, "runtime_s": round(plan.runtime_s, 3),
    }
