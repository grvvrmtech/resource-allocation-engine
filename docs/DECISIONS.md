# Decision log

Each entry says what was chosen, what was rejected and why, and what it costs us.

## D1. Pure optimization, not machine learning
**Rejected:** learning allocation patterns; a prediction + optimization hybrid.
**Why:** orders, trucks and travel times are known when planning starts. There is no record of past allocation decisions with outcomes to learn from.
**Cost:** travel times are treated as certain. The delay simulation measures how much that matters.

## D2. Amazon Last Mile data as the main source
**Rejected:** LaDe, Delhivery, synthetic only (see `DATA.md`).
**Why:** the only one of these with volumes, vehicle capacity, service times and real travel times together.
**Cost:** truck types and money values are not in the data and must be assumed.

## D3. Combine several vans' work into one planning day
**Rejected:** splitting a single van's route among smaller vehicles.
**Why:** 88% of depot-days have three or more vans, so real multi-van days exist. Splitting one route would be artificial, since one van already did it.
**Cost:** Amazon gives travel times only within a van's route. Times between different vans' zones are estimated from coordinates. The error is measured, not assumed (`docs/ANALYSIS.md`).

**How days are chosen:** first two qualifying depot-days per metro by date, first three "High" rated routes by ID. The rule was fixed before any algorithm ran, so days are not picked for flattering results.

## D4. An order is a delivery block: neighbouring zones worth about 40 minutes
**Rejected:** one stop per order (about 450 per day; hopeless for an exact solver, and dispatchers do not move single parcels between vans); one zone per order (about 60 per day, but a half-day van would take 10-15 of them, and exact route pricing explodes with route length).
**Why:** blocks keep every package's volume and service time, match how work is handed out, and give 5-7 orders per half-day van.
**Cost:** the path inside a block is fixed by a nearest-neighbour tour, so savings inside blocks are out of reach.

## D5. Money is modelled in rupees with assumed rates
**Why rupees:** the intended operator is Indian; the US data is a test bed for geography, volumes and times.
**Cost:** percentages depend on the assumed rates. The sensitivity analysis shows how much.

## D6. Repair travel times so that detours are never quicker
**Rejected:** using Amazon's averages as they are; symmetrising them.
**Why:** averages of real trips are inconsistent, and the exact solver assumes that skipping a stop never makes a route longer. Symmetrising would throw away real one-way effects.
**What went wrong first:** the first version treated blocks as points, so a truck could "teleport" across one for free and 57% of entries were shortened. Charging for the driving inside a block fixed it, and that driving is now part of route cost too.

## D7. Spread a truck's opening cost when deciding placements
**Rejected:** charging the first order the full activation and yard trips.
**Why:** on the ten real days, greedy then outsourced orders rather than open trucks. It averaged about ₹15,270 on normal days, *worse* than the naive baseline (₹13,080). Spreading the cost brought it to ₹11,690. A weak greedy would have flattered the exact solver.
**Cost:** a truck may be opened and then not fill up. A final pass closes any truck that costs more than outsourcing its orders.

## D8. Hungarian in rounds
**Rejected:** a single assignment (only one order per truck); an auction algorithm (same optimum, no benefit at this size).
**Why:** SciPy's `linear_sum_assignment` is exact and instant, and repeating it is the natural way to reach several orders per truck.
**Cost:** each round is optimal, the sequence is not. It hands work to every truck in round one, so it uses too many trucks on quiet days.

## D9. Large neighbourhood search as the scalable heuristic
**Rejected:** genetic algorithms (crossover breaks routes and needs repair anyway); pure simulated annealing with small swaps (slow to cross the barrier of closing a truck).
**Why:** removing and rebuilding part of a plan suits tightly constrained routing, and one of the moves empties a whole truck, which is where activation cost is saved. Regret insertion places the orders with fewest good options first.
**What went wrong first:** the search could empty a truck but never reopen one, the same flaw as D7. Fixing that, blurring insertion costs and adding a two-truck move helped a little. Running longer barely did; different seeds landed up to 5 points apart. So it now runs four short searches and keeps the best.
**Cost:** no proof of quality. The exact method supplies the bound that shows how good it is.

## D10. Exact method: column generation, then a MILP over routes
**Rejected:** solving the arc-based MILP directly (weak bound, slow; built as a cross-check); OR-Tools routing (a heuristic: no bound, no duals); listing every feasible route up front (too many when trucks hold seven orders).
**Why:** it gives three things at once: a plan, a proven bound and a price for each order and truck class. When the bound and plan differ, listing every route that could still close the gap proves optimality.
**Cost:** the hardest code in the repo, and quiet days are the slowest, because loose windows allow many near-equal routes. A time limit returns the best plan and bound found so far.

## D11. SciPy (HiGHS) for the route model, PuLP (CBC) for the cross-check
**Rejected:** Pyomo and CVXPY (extra layers we do not need); Gurobi and CPLEX (paid).
**Why:** column generation solves many small LPs and needs duals; SciPy runs HiGHS in-process, while PuLP starts a new process for each solve. PuLP reads like the maths, which suits a one-off verification model. Two solvers also mean one solver's bug cannot confirm itself.
