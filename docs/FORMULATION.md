# Problem formulation

## The business problem
Each morning a depot has delivery blocks to send out and a mixed fleet run by contractors parked around the city. The dispatcher must decide **which truck takes which blocks, in what sequence, and which blocks go to an outside carrier**.

It is hard by hand because choices interact: giving the only refrigerated van to a dry block because it is nearby forces an expensive outsourced cold delivery later.

It is a *decision* problem, not a prediction problem. Orders, trucks and travel times are known at planning time. That is why the track is optimization.

## Sets and data
| Symbol | Meaning |
|---|---|
| O | orders (delivery blocks): volume, service time, window, promised time, needs, priority |
| K, n_k | truck classes (same yard, size, capabilities, shift, cost) and how many of each |
| R_k | every feasible route for class k: ordered lists of orders that satisfy all hard constraints |
| c_r | cost of route r (₹) |
| a_or | 1 if route r visits order o |
| p_o | cost of outsourcing order o (₹) |

## (a) Decision variables
- y_r ∈ {0,1}: run route r
- u_o ∈ {0,1}: outsource order o

Sequence and timing live inside a route, so they need no variables of their own.

## (b) Objective: minimise the day's cost in ₹

    min  Σ_r c_r y_r + Σ_o p_o u_o
    c_r = truck activation + ₹/min × driving minutes + Σ_stops ₹/min late × minutes past the promised time

One currency rather than weighted scores: weights such as "0.4 distance, 0.3 lateness" cannot be defended to a finance team, and they would make shadow prices meaningless.

## (c) Constraints
**Linking routes together**

| Constraint | Form | Business source |
|---|---|---|
| Every order is delivered or outsourced | Σ_r a_or y_r + u_o ≥ 1 | Customer commitment |
| Only trucks we have | Σ_{r∈R_k} y_r ≤ n_k | Fleet size |

**Hard, built into every route**

| | Constraint | Business source |
|---|---|---|
| H1 | Truck has every capability the order needs | Food safety, access |
| H2 | Volume ≤ truck capacity | Physical space |
| H3 | Arrive before receiving closes; early trucks wait | Customer hours |
| H4 | Finish at the yard before the shift ends | Driver hours |
| H5 | Blocks ≤ the truck's limit | Loading practicality |

**Soft, priced in the objective**

| | Preference | Price |
|---|---|---|
| S1 | Drive less | ₹ per driving minute, by truck |
| S2 | Arrive by the promised time | ₹ per minute late × priority |
| S3 | Use fewer trucks | Activation cost |
| S4 | Deliver in-house | Outsourcing cost × priority |

Outsourcing is always available, so **the model can never be infeasible**. A bad day shows up as cost, not as a solver error.

## Why this formulation
| Alternative | Verdict |
|---|---|
| One truck to one order (assignment problem) | Rejected: trucks carry several orders. Kept as the *One drop per truck* scenario, where it is exact |
| Generalised assignment (capacity only) | Rejected: an order's cost depends on which others share its truck, which a linear x_ij cannot express |
| Arc-based routing MILP (x_ijk with big-M times) | Correct but weakly bounded, so slow. Built as an independent cross-check |
| **Route-based set covering** | **Chosen:** tight bound, and dual prices with a direct business meaning |

Using ≥ in the cover constraint is safe only if skipping a stop never makes a route longer. Averaged real travel times can break that, so travel times are first reduced to shortest paths (see `travel.py`).
