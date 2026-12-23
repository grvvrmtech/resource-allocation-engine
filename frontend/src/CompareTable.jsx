import { number, rupees } from "./format.js";

const ROWS = [
  ["Total cost", (p) => p.metrics.cost, rupees, -1],
  ["Above the best possible", (p) => p.gap, (x) => (x == null ? "–" : `${number(x, 1)}%`), -1],
  ["Orders outsourced", (p) => p.metrics.outsourced, number, -1],
  ["Delivered on time", (p) => p.metrics.on_time_pct, (x) => `${number(x)}%`, 1],
  ["Trucks used", (p) => p.metrics.trucks_used, number, 0],
  ["Driving hours", (p) => p.metrics.drive_hours, (x) => number(x, 1), 0],
  ["Space filled", (p) => p.metrics.volume_fill_pct, (x) => `${number(x)}%`, 0],
  ["Hard rules met", (p) => p.metrics.constraint_satisfaction_pct, (x) => `${number(x)}%`, 0],
  ["Average cost with random delays", (p) => p.delays.mean_cost, rupees, -1],
  ["Time to plan", (p) => p.metrics.runtime_s, (x) => (x < 0.1 ? "under 0.1 s" : `${number(x, 1)} s`), 0],
];

export default function CompareTable({ strategies, plans, pending }) {
  const costs = Object.values(plans).map((p) => p.metrics.cost);
  const top = Math.max(...costs, 1);
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr><th scope="col"><span className="sr">Measure</span></th>
            {strategies.map((s) => <th key={s.name} scope="col" title={s.about}>{s.label}</th>)}</tr>
        </thead>
        <tbody>
          {ROWS.map(([name, get, show, better]) => {
            const values = strategies.map((s) => (plans[s.name] ? get(plans[s.name]) : null));
            const known = values.filter((v) => v != null);
            const best = better && known.length > 1 && new Set(known).size > 1 ? (better < 0 ? Math.min(...known) : Math.max(...known)) : null;
            return (
              <tr key={name}>
                <th scope="row">{name}</th>
                {values.map((v, i) => (
                  <td key={strategies[i].name} className={v != null && best != null && Math.abs(v - best) < 0.05 ? "best" : ""}>
                    {v == null ? (plans[strategies[i].name] ? "–" : pending ? "…" : "–") : show(v)}
                    {name === "Total cost" && v != null && <span className="bar" style={{ width: `${(100 * v) / top}%` }} />}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
