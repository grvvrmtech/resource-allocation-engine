import { clock, NEEDS, number, PRIORITY, rupees } from "./format.js";

export default function OrderDetail({ order, plans, onRemove, onClose }) {
  return (
    <section className="detail" aria-live="polite">
      <header>
        <h2>Order {order.id}</h2>
        <button className="plain" onClick={onClose}>Close</button>
      </header>
      <dl>
        <div><dt>Volume</dt><dd>{number(order.volume_l)} l</dd></div>
        <div><dt>On site</dt><dd>{number(order.service_min)} min</dd></div>
        <div><dt>Customer stops</dt><dd>{order.stops}</dd></div>
        <div><dt>Receives</dt><dd>{clock(order.ready)}–{clock(order.close)}</dd></div>
        <div><dt>Promised by</dt><dd>{clock(order.due)}</dd></div>
        <div><dt>Priority</dt><dd>{PRIORITY[order.priority]}</dd></div>
        <div><dt>Needs</dt><dd>{order.needs.map((n) => NEEDS[n] ?? n).join(", ") || "Nothing special"}</dd></div>
      </dl>
      <div className="why">
        {plans.map((p) => {
          const e = p.explanations[order.id];
          if (!e) return null;
          return (
            <article key={p.strategy}>
              <h3>{p.label}</h3>
              <p>{e.summary}</p>
              {e.shadow_price != null && (
                <p className="note">Serving one more order like this would add about {rupees(e.shadow_price)} to the day (shadow price).</p>
              )}
              <ul>
                {e.alternatives.map((a) => (
                  <li key={a.truck} className={!a.possible ? "no" : a.extra_cost < -0.5 ? "missed" : ""}>
                    <b>{a.truck}</b> {a.reason}
                  </li>
                ))}
              </ul>
            </article>
          );
        })}
      </div>
      <button onClick={() => onRemove(order.id)}>Remove this order and replan</button>
    </section>
  );
}
