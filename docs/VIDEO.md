# Five-minute walkthrough outline

Talk about decisions, not code. Practise once with a timer.

| Time | Show | Say |
|---|---|---|
| 0:00-1:00 | The app, *Short of trucks* | The problem: which truck takes what, and what to outsource. Everything is known at planning time, so this is optimization, not prediction |
| 1:00-3:00 | Compare Hungarian with Exact, then `DECISIONS.md` | Why routes are the variables: an order's cost depends on what shares its truck. Why not the arc MILP: a 72% weak bound against 6%. Why greedy failed at first (D7) |
| 3:00-4:30 | Comparison table, an order's explanation, shadow prices | 24.5% cheaper than nearest-truck; proven optimal on 43 of 50 cases. What did not work: the search could not reopen trucks; the Amazon comparison was wrong the first time |
| 4:30-5:00 | *What if* menu | Plan with a 15% buffer. With more time: live re-planning and rush-hour travel times |

## Questions to be ready for
- **Explain a shadow price.** What the day's cost would change by if one constraint loosened by one unit.
- **How do you know it is optimal?** The LP over all routes is a lower bound. If the plan costs more, we list every route cheap enough to close the gap and solve again.
- **What if a truck could make two trips?** Let a route pass through the depot again; pricing gains one more state.
- **Why did Hungarian lose?** Each round is optimal, but round one gives every truck an order, so all eight get opened.
- **Did you use AI tools?** Answer honestly, and say what you decided, checked and changed.
