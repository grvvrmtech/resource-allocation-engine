import { clock } from "./format.js";

/** One row per truck: driving is the line, each delivery a block, waiting the gap before it. */
export default function Timeline({ instance, plan, colours, selected, truck, onSelect, onTruck }) {
  const start = Math.min(...instance.trucks.map((t) => t.shift_start));
  const end = Math.max(...instance.trucks.map((t) => t.shift_end), ...plan.routes.map((r) => r.back));
  const x = (m) => `${(100 * (m - start)) / (end - start)}%`;
  const hours = [];
  for (let h = Math.ceil(start / 60); h * 60 <= end; h += 1) hours.push(h * 60);
  const routes = Object.fromEntries(plan.routes.map((r) => [r.truck, r]));
  return (
    <div className="timeline" role="group" aria-label="Truck schedule">
      <div className="hours" aria-hidden="true">
        {hours.map((h) => <span key={h} style={{ left: x(h) }}>{h / 60}</span>)}
      </div>
      {instance.trucks.map((t) => {
        const r = routes[t.id];
        return (
          <div key={t.id} className={`row${truck && truck !== t.id ? " dim" : ""}`}>
            <button className="truck" style={{ "--c": r ? colours[t.id] : "#c3cbc7" }} aria-pressed={truck === t.id}
              onClick={() => onTruck(t.id)} title={`${t.kind}, ${t.capacity_l} litres, ${t.yard}`}>
              {t.id}<small>{t.kind}</small>
            </button>
            <div className="lane">
              {hours.map((h) => <i key={h} style={{ left: x(h) }} />)}
              <span className="shift" style={{ left: x(t.shift_start), right: `calc(100% - ${x(t.shift_end)})` }} />
              {r ? (
                <>
                  <span className="drive" style={{ left: x(t.shift_start), right: `calc(100% - ${x(r.back)})`, background: colours[t.id] }} />
                  {r.stops.map((s) => (
                    <button key={s.order} className={`stop${s.late_min > 0.5 ? " late" : ""}${selected === s.order ? " on" : ""}`}
                      style={{ left: x(s.start), width: `calc(${x(s.leave - s.start + start)} - 2px)`, background: colours[t.id] }}
                      onClick={() => onSelect(s.order)}
                      aria-label={`${s.order}, ${clock(s.start)} to ${clock(s.leave)}${s.late_min > 0.5 ? `, ${Math.round(s.late_min)} minutes late` : ""}`}
                      title={`${s.order}: ${clock(s.start)}–${clock(s.leave)}${s.late_min > 0.5 ? `, ${Math.round(s.late_min)} min late` : ""}`} />
                  ))}
                </>
              ) : <em>parked</em>}
            </div>
          </div>
        );
      })}
    </div>
  );
}
