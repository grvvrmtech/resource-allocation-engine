import { clock, rupees } from "./format.js";

/** Shadow prices from the exact method, in business language. */
export default function Prices({ plan, orders }) {
  if (!plan) return null;
  if (!plan.class_prices) {
    return <p className="note">Shadow prices need the exact method to finish, and it ran out of time on this day. Try a day with fewer trucks.</p>;
  }
  const trucks = [...plan.class_prices].sort((a, b) => b.price - a.price);
  const dearest = orders
    .map((o) => ({ o, price: plan.explanations[o.id]?.shadow_price }))
    .filter((x) => x.price != null).sort((a, b) => b.price - a.price).slice(0, 5);
  const top = Math.max(1, ...trucks.map((t) => t.price), ...dearest.map((d) => d.price));
  const row = (key, name, value) => (
    <li key={key}><span>{name}</span><span className="meter"><i style={{ width: `${(100 * value) / top}%` }} /></span><b>{rupees(value)}</b></li>
  );
  return (
    <div className="prices">
      <div>
        <h3>What one more truck could save today</h3>
        <ul>{trucks.map((t) => row(t.trucks[0], `${t.kind}, ${t.yard}, from ${clock(t.shift_start)}`, t.price))}</ul>
        <p className="note">Estimates. When we re-planned with the extra truck, savings averaged 11% lower. ₹0 means that type is not a bottleneck.</p>
      </div>
      <div>
        <h3>Most expensive orders to serve</h3>
        <ul>{dearest.map(({ o, price }) => row(o.id, `${o.id}${o.needs.length ? `, ${o.needs.map((n) => (n === "reefer" ? "refrigerated" : "tail-lift")).join(", ")}` : ""}${o.priority > 1 ? ", priority" : ""}`, price))}</ul>
        <p className="note">Roughly what dropping the order would save today, so a sensible minimum price.</p>
      </div>
    </div>
  );
}
