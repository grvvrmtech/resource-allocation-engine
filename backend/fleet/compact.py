"""Second formulation: the textbook arc-based MILP, solved with PuLP/CBC.

x[i,j,k] = 1 if truck k drives from i to j. Times are linked with big-M constraints, which
makes the LP bound weak. It is here to check the route-based solver with different
variables, a different library and a different MILP engine, and to show why the route
formulation was chosen. Practical up to roughly 8 orders.
"""
from __future__ import annotations

import time
from math import inf

import pulp

from .models import Plan
from .problem import Problem


def compact_milp(p: Problem, time_limit_s: float = 60.0, relax: bool = False) -> Plan:
    """relax=True solves only the LP relaxation; its value is in `lower_bound`."""
    start = time.perf_counter()
    n, buffer = p.n, p.cfg.travel_buffer
    kind = "Continuous" if relax else "Binary"
    m = pulp.LpProblem("fleet", pulp.LpMinimize)
    outsourced = {o: pulp.LpVariable(f"u_{o}", 0, 1, kind) for o in range(n)}
    x, late, cost = {}, {}, [p.outsource[o] * outsourced[o] for o in range(n)]
    for k, truck in enumerate(p.trucks):
        able = [o for o in range(n) if p.route_cost(k, [o]) < inf]
        nodes = ["yard", *able]
        for i in nodes:
            for j in nodes:
                if i != j:
                    x[i, j, k] = pulp.LpVariable(f"x_{i}_{j}_{k}", 0, 1, kind)
        used = pulp.lpSum(x["yard", j, k] for j in able)
        m += used <= 1
        cost.append(truck.fixed_cost * used)
        t = {o: pulp.LpVariable(f"t_{o}_{k}", p.orders[o].ready, truck.shift_end) for o in able}  # service start
        begin = truck.shift_start + p.cfg.load_min
        for o in able:
            order = p.orders[o]
            visits = pulp.lpSum(x[i, o, k] for i in nodes if i != o)
            m += visits == pulp.lpSum(x[o, j, k] for j in nodes if j != o)
            cost.append(p.rate[k] * (p.first[k][o] * x["yard", o, k] + p.last[k][o] * x[o, "yard", k]
                                     + order.drive_min * visits))
            m += t[o] >= begin + buffer * p.first[k][o] * x["yard", o, k]
            m += t[o] + p.service[o] + buffer * p.last[k][o] <= truck.shift_end + truck.shift_end * (1 - visits)
            m += t[o] <= order.close + truck.shift_end * (1 - visits)
            late[o, k] = pulp.LpVariable(f"late_{o}_{k}", 0)
            m += late[o, k] >= t[o] - order.due - truck.shift_end * (1 - visits)
            cost.append(p.late_rate[o] * late[o, k])
            for j in able:
                if j != o:
                    gap = p.service[o] + buffer * p.drive[o][j]
                    m += t[j] >= t[o] + gap - (truck.shift_end + gap) * (1 - x[o, j, k])
                    cost.append(p.rate[k] * p.drive[o][j] * x[o, j, k])
        stops = {o: pulp.lpSum(x[i, o, k] for i in nodes if i != o) for o in able}
        m += pulp.lpSum(p.orders[o].volume_l * v for o, v in stops.items()) <= truck.capacity_l
        m += pulp.lpSum(stops.values()) <= truck.max_stops
    for o in range(n):
        m += pulp.lpSum(v for (_, j, _), v in x.items() if j == o) + outsourced[o] == 1
    m.setObjective(pulp.lpSum(cost))
    m.solve(pulp.PULP_CBC_CMD(msg=False, timeLimit=time_limit_s, gapRel=0.0))
    value = pulp.value(m.objective)
    plan = Plan({}, strategy="compact", runtime_s=time.perf_counter() - start)
    if relax:
        plan.lower_bound = value
        return plan
    for k in range(p.m):
        after = {i: j for (i, j, kk), v in x.items() if kk == k and (v.value() or 0) > 0.5}
        node, route = after.get("yard"), []
        while node is not None and node != "yard":
            route.append(node)
            node = after[node]
        if route:
            plan.routes[k] = route
    # CBC reports "Optimal" even when it stops on time, so check the clock and the solution status
    done = m.sol_status == pulp.LpSolutionOptimal and plan.runtime_s < time_limit_s
    plan.status, plan.lower_bound = ("optimal", value) if done else ("heuristic", None)
    return plan
