# What we learned

Ten real Amazon depot-days (two per metro, three vans' work each, 21-28 orders), five scenarios, five strategies. "Gap" means cost above a **proven** lower bound. Costs use our assumed rates (`backend/fleet/scenarios.py`), so read the percentages, not the rupees.

## 1. Which algorithm wins, and when

![Gap by strategy](gaps.png)

| Average cost (₹) | Nearest truck | Greedy | Hungarian | Search | Exact | Exact saves vs nearest | Proven optimal |
|---|---|---|---|---|---|---|---|
| Normal day | 13,077 | 11,689 | 12,631 | 9,970 | **9,878** | 24.5% | 5 of 10 |
| Short of trucks | 21,237 | 19,192 | 18,789 | 16,216 | **16,042** | 24.5% | 10 of 10 |
| Cold chain rush | 17,169 | 14,673 | 15,345 | 12,087 | **12,072** | 29.7% | 8 of 10 |
| Tight windows | 20,326 | 15,539 | 15,840 | 12,931 | **12,857** | 36.7% | 10 of 10 |
| One drop per truck | 33,329 | 28,749 | **28,423** | **28,423** | **28,423** | 14.7% | 10 of 10 |

Every plan met 100% of hard constraints, as checked by a validator that shares no pricing code with the solvers.

**When does Hungarian win?** When each truck makes one delivery. It is then provably optimal, in a millisecond. It also beat greedy on 6 of 10 truck-short days, where every truck will be used anyway.

**When does greedy win?** When trucks are plentiful. Hungarian gives every truck an order in round one, so it opens all eight. Greedy opened 6.8 on normal days, and the exact plan needed 5.9. Greedy won 9 of 10 normal days.

**The bigger lesson:** batching one round optimally does not make the day optimal. Both one-pass methods sit 18-30% above the bound because the cost of an order depends on *which others share its truck*, and neither can take back an early choice. Being able to undo decisions was worth far more than making each one well.

**When does the difference matter least?** When there are no combinations to get right: with one drop per truck, greedy is within 1.1%.

## 2. Two exact formulations

| Orders | Arc MILP: LP bound below optimum | Route model: LP bound below optimum | Arc MILP time | Route model time |
|---|---|---|---|---|
| 4 | 63% | 7% | 0.3 s | 0.3 s |
| 6 | 73% | 7% | 3.2 s | 0.5 s |
| 8 | 72% | 6% | 80 s* | 0.6 s |

*Two of five runs hit the 120 s limit. The two models reached the same cost in all 15 cases, using different variables, libraries and solvers. The weak bound comes from big-M time constraints: half a truck can "arrive" almost anywhere.

## 3. What limits the day: shadow prices

Averages over five truck-short days, each checked by actually re-solving with the change:

| | Shadow price | Real saving |
|---|---|---|
| One more medium truck | ₹3,963 | ₹3,586 |
| One more refrigerated truck | ₹2,817 | ₹2,268 |
| One more small truck | ₹2,519 | ₹2,265 |

**In business terms:**
- On a truck-short day, hiring one more medium van is worth up to about ₹3,600 a day *after* its own running costs. Above that, outsource instead.
- An order's shadow price is roughly what the day would save without it, so it works as a minimum price. They ranged from about ₹460 to ₹2,280; the dearest often needed refrigeration.

Across 50 checks the correlation was 0.98. Order prices were off by ₹92 on average. **Truck prices ran 12% too high**, because the LP may use fractions of routes and real trucks cannot. Treat them as a ceiling.

## 4. Sensitivity and what-if

**Input sensitivity** (exact plans, five days):

| Change | Cost | What the plan does |
|---|---|---|
| Driving cost +50% | +10% | Barely changes: 0.6 h less driving |
| Outsourcing price +50% | +31% | Barely changes: capacity, not price, decides what is outsourced |
| Truck capacity -15% | +14.5% | 1.6 more orders outsourced |
| Truck capacity +15% | -11.6% | 1.6 fewer orders outsourced |
| Lateness price ×4 (tight windows) | +4.9% | Slightly more trucks and outsourcing |

The *plan* is stable when prices are wrong; only the *bill* moves. That is reassuring, since our prices are assumptions.

**What if** (cold chain rush; starting cost ₹12,447):

| Change | Cost |
|---|---|
| Every truck holds 20% more | **-12.2%** |
| One more refrigerated truck | **-8.7%** |
| Shifts one hour shorter | +8.0% |
| Customers close an hour earlier | +0.7% |
| Shifts one hour longer | no change |
| Largest truck breaks down | no change |

**Volume and refrigeration are the binding constraints.** Overtime buys nothing, and the largest truck is not worth its activation cost on this day. Differences under about 2-4% are within the solver's remaining gap here, so "no change" is as much as we can claim.

## 5. Do the plans survive real traffic?

Each fixed plan was replayed 500 times with random delays (20% spread) on tight-window days:

| Plan | Planned cost | Cost with delays | On time | Routes into overtime |
|---|---|---|---|---|
| Nearest truck | 21,181 | 21,718 | 78% | 4% |
| Greedy | 15,510 | 16,257 | 73% | 10% |
| Search | 13,057 | 13,522 | 81% | 9% |
| Exact | 12,951 | 13,363 | 81% | 12% |
| **Exact, planned with 15% extra travel time** | 13,397 | 13,405 | **88%** | **6%** |

- Optimal plans stay cheapest, but they use up slack, so they overrun shifts more often.
- **Planning with 15% extra travel time costs almost nothing in practice** and halves overtime. That is what we would deploy.
- If traffic is 20% slower than expected, the exact plan's lead over search disappears (₹15,422 against ₹15,404). Proving the last 1% is pointless when travel times are that uncertain.

## 6. Growing the problem

![Runtime by size](scaling.png)

Synthetic tight-window days, three per size, up to 180 seconds for the exact method:

| Orders | Exact | Search: average gap | Greedy: average gap |
|---|---|---|---|
| 9-38 | Proven optimal, 0.4-23 s | 0.4% | 21% |
| 48-55 | Proven optimal, 16-35 s | 3.6% | 15% |
| 71-78 | Stopped 1.2-2.4% above the bound, 81-180 s | 5.9% | 23% |

**When to switch.** Up to about 60 orders, use the exact method. Beyond that, use the search and accept roughly 4-7%, or split the day by area and solve each part exactly. Loose windows bring that point down to about 25 orders. Window tightness matters more than order count: an 18-order day once took longer than a 38-order one.

## 7. Against Amazon's own split
Same three vans, same blocks, free to swap blocks between vans: driving fell by **1.3% on average**, with no gain on several days. Amazon's split was already good. This is a fair limit on our claims: the big savings come from choosing a mixed fleet's trucks and what to outsource, not from out-routing Amazon.

*The first version of this test showed 6%. It was wrong: the vans lacked the refrigeration and tail-lifts we had added to orders, so blocks went undelivered.*

## 8. Business impact
On a normal day the exact plan costs ₹3,199 less than nearest-truck dispatch (24.5%): ₹1,366 less outsourcing, ₹1,070 less activation, ₹751 less driving. Over 300 working days that is about **₹9.6 lakh a year for each group of three vans**, under our assumed rates. Against greedy, a fairer picture of a competent dispatcher, the saving is 15.5%.

## 9. Where it breaks

| Failure | How we would notice | What to do |
|---|---|---|
| **Quiet days take longest.** Loose windows leave many near-equal routes; half the normal days hit the limit with 0-4% still unproven | Status is "bounded" and the gap is reported | Accept a gap under 2%, or use the search |
| **Stale input.** A truck is off the road but still listed | A plan is rejected when a driver checks in | Refuse to plan on data older than a set age; re-solve on any truck change |
| **An impossible day.** More work than trucks | Outsourcing is always allowed, so the model stays feasible | Alert when outsourcing passes a threshold; that is a staffing problem |
| **Wrong travel times.** Between vans our estimate is off by 1.4 min on a 5.8 min trip (25%), though with no overall bias | On-time rate drifts below the simulation | Refit weekly from GPS; plan with a buffer |
| **Search gets unlucky.** Its worst day was 4.7% above the bound | Compare with the exact bound overnight | More restarts |

## 10. In production
- **Input:** orders and truck status arrive from the order and fleet systems as events, and a planning day is built from the latest snapshot.
- **When to solve:** a full solve overnight; re-solve on a cancelled order, a new priority order or a truck breakdown, at most every 10-15 minutes.
- **Re-solving during the day:** fix the stops already done or under way, start each truck from its current position, and run the search. It needs a cost for changing drivers' plans, or every re-solve reshuffles everyone. *This is designed, not built.*
- **Fallback:** if the solver fails, greedy gives a valid plan in milliseconds. The validator checks every plan before release.

Experiment log: every run is in [`results/mlflow_runs.csv`](../results/mlflow_runs.csv); [screenshot](mlflow.png).

## 11. Simplifications, and whether they are acceptable
| Simplification | Acceptable? |
|---|---|
| Path inside a block is fixed | Yes. Zones match how drivers work |
| Constant travel times | Only with the buffer; peak hours need time-dependent travel |
| One trip per truck per day | Yes for six-hour shifts |
| Fleet, prices, refrigeration and priority are assumed | For comparing algorithms, yes. For a real business case, replace them with actuals |
| Ten days, three vans each | Enough to rank algorithms; too few to promise a savings figure |
