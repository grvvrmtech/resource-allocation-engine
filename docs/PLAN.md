# Build plan

| Rubric dimension | Weight | Where it is answered |
|---|---|---|
| Problem framing and approach rationale | 25% | `docs/FORMULATION.md`, write-up section 1 |
| Algorithm selection and alternatives | 30% | `docs/DECISIONS.md`: each choice names what was rejected and why |
| Technical execution and correctness | 25% | `backend/`: independent validator, two exact models that check each other, tests |
| Results and honest error analysis | 10% | `docs/ANALYSIS.md`, `results/` |
| Communication | 10% | UI, README, 2-page write-up |

## Phases
1. **Scope and data:** scope, plan, data choice, setup, download script, loader, exploration, fleet setup
2. **Problem definition:** formulation, domain model, zones to orders, travel times, fleet and scenarios, cost engine, validator
3. **Algorithms:** nearest-truck baseline, greedy insertion, Hungarian rounds, arc MILP, column generation, large neighbourhood search
4. **Explanations and stress tests:** decision explanations, what-if, delay simulation
5. **Experiments:** benchmark with MLflow, sensitivity and shadow prices, scalability
6. **Application:** FastAPI, React map and comparison, timeline and controls
7. **Deployment:** Dockerfile, docker compose
8. **Write-up:** analysis, README, PDF, video outline

Tests are committed with the code they check. Fixes get their own commits.

## Out of scope
- **Machine learning.** One track, done deeply. Everything needed is known at planning time, so this is a decision problem rather than a prediction problem.
- **Live re-dispatch.** Designed in `docs/ANALYSIS.md`, not built.
