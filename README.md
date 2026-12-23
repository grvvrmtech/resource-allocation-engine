# Resource Allocation Engine: delivery fleet

Decides **which truck takes which delivery orders, in what sequence, and which orders go to an outside carrier**, at the lowest total cost. It compares five strategies on real Amazon delivery data and proves how close each one is to the best possible plan.

| | |
|---|---|
| Domain | Delivery fleet: trucks assigned to delivery orders |
| Track | **C, Applied Optimization** (Pure Optimization); scenario S1, Supply Chain |
| Data | 2021 Amazon Last Mile Routing Research Challenge, plus labelled synthetic days ([docs/DATA.md](docs/DATA.md)) |
| Stack | Python 3.12, SciPy/HiGHS, PuLP/CBC, FastAPI, React, Leaflet. All free, no API keys |

![The two-plan comparison](docs/ui.png)

## Run it

**With Docker**
```bash
docker compose up --build        # then open http://localhost:8000
```

**Without Docker** (Python 3.11-3.13, Node 20 or newer), in two terminals:
```bash
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn api.main:app --port 8000
```
```bash
cd frontend
npm install
npm run dev                      # then open http://localhost:5173
```

It works straight away on five synthetic days. For the ten real days used in the results:
```bash
python data/download_amazon.py   # fetches only the 30 routes needed, plus the 79 MB route index
python data/prepare_days.py      # run it inside the backend environment
```
The Amazon licence (CC BY-NC 4.0) does not suit redistribution here, so the data is not in the repo. The map background needs internet; without it the map still draws, on plain grey.

## Test it
```bash
cd backend && pip install -r requirements-dev.txt && pytest
```
The tests check each hard constraint, check route pricing and Hungarian against brute force, and check that two independent exact models agree.

## Reproduce the results
```bash
python experiments/run.py                 # everything; well over an hour on 2 cores
python experiments/run.py benchmark       # or one part
mlflow ui --backend-store-uri sqlite:///mlflow.db
```
Seeds are fixed, and the heuristics stop on iteration counts, so their costs repeat exactly. Runtimes, and the exact method on days where it reaches its time limit, depend on the machine.

## The five strategies
| Strategy | How it decides |
|---|---|
| Nearest truck | Orders as booked, each to the closest truck that fits. The baseline |
| Greedy insertion | Hardest orders first, each where it adds least cost |
| Hungarian rounds | Best one-order-per-truck matching, repeated |
| Neighbourhood search | Repeatedly removes part of a plan and rebuilds it |
| Exact method | Column generation and MILP: a plan, a proven bound and shadow prices |

## Find your way around
| Path | What |
|---|---|
| [docs/ANALYSIS.md](docs/ANALYSIS.md) | **What we learned from comparing the algorithms** |
| [docs/FORMULATION.md](docs/FORMULATION.md) | Variables, objective, constraints |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Every choice, what was rejected, and what went wrong |
| [docs/DATA.md](docs/DATA.md) | Data source, findings, assumptions |
| [docs/PLAN.md](docs/PLAN.md) | Build plan mapped to the scoring rubric |
| `write-up/` | Two-page technical write-up (PDF) |
| `backend/fleet/` | Engine: model, cost, validator, explanations, strategies |
| `backend/api/` | FastAPI service |
| `frontend/` | React app |
| `experiments/`, `results/` | Experiment code and its output |

Walkthrough video: _link to be added_
