# Data

## Choice
| Dataset | Verdict | Reason |
|---|---|---|
| **2021 Amazon Last Mile Routing Research Challenge** | **Main source** | Real stops, package sizes, van capacity, planned service times and stop-to-stop travel times |
| LaDe (Cainiao) | Rejected | The fields we saw have no package size or vehicle capacity |
| Delhivery | Rejected | Trips between hubs, not city deliveries; licence not confirmed |
| Solomon benchmark | Not used as data | No capabilities, mixed costs or outsourcing |
| Synthetic only | Rejected as the only source | Easy to tune until the algorithms look good |

**Synthetic days are still used** for demos and controlled tests, and are always labelled `synthetic`. They are written in Amazon's file format and go through the same loader as the real files.

## Licence
The Amazon data is CC BY-NC 4.0, so it is downloaded by script and never committed. Please cite: Merchán et al. (2022), *2021 Amazon Last Mile Routing Research Challenge: Data Set*, Transportation Science, doi:10.1287/trsc.2022.1173.

## What the data cannot tell us
- No package weight, so capacity is measured in **volume**
- No road distance, so driving cost is per **minute**
- No truck types, costs, refrigeration needs or priorities: these are **our assumptions**
- Travel times are past averages with no rush-hour pattern
- Coordinates were shifted for privacy
- Service times are Amazon's planned values, not measurements

## What the full training set shows
Computed by `experiments/explore.py` over all 6,112 routes and 1.46 million packages (`results/explore.json`).

| Question | Finding | Consequence |
|---|---|---|
| Do vans share a depot and date? | 461 of 521 depot-days have 3 or more vans | We can build real multi-van days |
| Do vans overlap? | About 1 van pair in 19,000 shares a zone | Zones are a natural unit of assignment |
| How full are vans? | Median 74%, 90th percentile 95% | Capacity is a real constraint. Published work that ignores it does so for *sequencing*, not assignment |
| Are there windows? | 7.8% of packages; median length 8 h, 1% are 4 h or shorter | Windows are loose; tight ones must be tested as a scenario |
| Impossible windows? | None end before departure | No cleaning needed |
| Missing zones? | 0.7% of stops | Use the nearest stop's zone |
| Work per van? | Median 4.5 h of service, 20 zones, 150 stops | |
