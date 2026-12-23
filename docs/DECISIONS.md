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
