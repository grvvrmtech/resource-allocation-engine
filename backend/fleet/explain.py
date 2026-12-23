"""Plain-language reasons for a decision. Works for any plan, whichever strategy made it."""
from __future__ import annotations

from math import inf

from .models import Plan
from .problem import EPS, Problem


NEED_NAMES = {"reefer": "refrigeration", "liftgate": "tail-lift"}


def clock(minutes: float) -> str:
    m = int(round(minutes))
    return f"{m // 60 % 24:02d}:{m % 60:02d}"


def _why_not(p: Problem, k: int, route: list[int], o: int) -> str:
    """First hard constraint that stops order o joining truck k's route."""
    truck, order = p.trucks[k], p.orders[o]
    missing = sorted(set(order.needs) - set(truck.capabilities))
    if missing:
        return f"has no {' or '.join(NEED_NAMES.get(x, x) for x in missing)}"
    if p.route_cost(k, [o]) == inf:
        return "cannot do this order even with an empty day"
    if len(route) >= truck.max_stops:
        return f"already has its limit of {truck.max_stops} orders"
    over = sum(p.orders[x].volume_l for x in route) + order.volume_l - truck.capacity_l
    if over > EPS:
        return f"would be {over:,.0f} litres over capacity"
    return "no position in its route meets every delivery window and the shift end"


def explain(p: Problem, plan: Plan, o: int) -> dict:
    order = p.orders[o]
    home = next((k for k, r in plan.routes.items() if o in r), None)
    out = {"order": order.id, "outsource_cost": round(p.outsource[o], 2), "alternatives": [],
           "shadow_price": None if plan.order_prices is None else round(plan.order_prices[o], 2)}
    if home is not None:
        route = plan.routes[home]
        without = [x for x in route if x != o]
        here = p.route_cost(home, route) - p.route_cost(home, without)
        stop = next(s for s in p.schedule(home, route) if s.order == o)
        out |= {"truck": p.trucks[home].id, "position": route.index(o) + 1, "stops": len(route),
                "arrive": clock(stop.arrive), "late_min": round(stop.late_min, 1), "added_cost": round(here, 2)}
        saving = p.outsource[o] - here
        out["summary"] = (f"{p.trucks[home].id} delivers this as stop {route.index(o) + 1} of {len(route)}, arriving "
                          f"{clock(stop.arrive)}. It adds ₹{here:,.0f} to the route"
                          + (f", ₹{saving:,.0f} less than outsourcing." if saving >= 0 else
                             f", ₹{-saving:,.0f} more than outsourcing."))
    else:
        here = p.outsource[o]
        out |= {"truck": None, "added_cost": round(here, 2)}
        out["summary"] = f"Outsourced for ₹{here:,.0f}."
    for k, truck in enumerate(p.trucks):
        if k == home:
            continue
        route = plan.routes.get(k, [])
        cost, _ = p.best_insertion(k, route, o)
        if cost == inf:
            row = {"truck": truck.id, "possible": False, "reason": _why_not(p, k, route, o), "extra_cost": None}
        else:
            extra = cost - here
            opens = " (it is parked, so this includes opening it)" if not route else ""
            row = {"truck": truck.id, "possible": True, "extra_cost": round(extra, 2),
                   "reason": (f"would cost ₹{extra:,.0f} more{opens}" if extra >= 0.5 else
                              f"would cost ₹{-extra:,.0f} less: this strategy missed it" if extra <= -0.5 else
                              "would cost the same")}
        out["alternatives"].append(row)
    out["alternatives"].sort(key=lambda r: (not r["possible"], r["extra_cost"] or 0))
    if home is None:
        possible = [r for r in out["alternatives"] if r["possible"]]
        out["summary"] += (" No truck can fit it into its current route." if not possible else
                           " Every truck that could fit it would cost more."
                           if possible[0]["extra_cost"] >= 0 else
                           " A cheaper truck was available, so this strategy missed a saving.")
    return out
