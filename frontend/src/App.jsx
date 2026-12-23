import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { applyWhatIf, getInstance, getOptions, solve } from "./api.js";
import CompareTable from "./CompareTable.jsx";
import { number, rupees, truckColours } from "./format.js";
import OrderDetail from "./OrderDetail.jsx";
import PlanMap from "./PlanMap.jsx";
import Prices from "./Prices.jsx";
import Timeline from "./Timeline.jsx";

const COSTS = [
  ["drive_cost_factor", "Driving cost", 0.5, 2, 0.1, (v) => `×${v.toFixed(1)}`],
  ["outsource_base", "Outsourcing, per order", 0, 1500, 50, rupees],
  ["late_per_min", "Lateness, per minute", 0, 20, 1, rupees],
  ["travel_buffer", "Allow for slower travel", 1, 1.6, 0.05, (v) => `+${Math.round((v - 1) * 100)}%`],
];

export default function App() {
  const [options, setOptions] = useState(null);
  const [day, setDay] = useState("");
  const [scenario, setScenario] = useState("normal");
  const [instance, setInstance] = useState(null);
  const [plans, setPlans] = useState({});
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const [sides, setSides] = useState(["nearest", "exact"]);
  const [selected, setSelected] = useState(null);
  const [truck, setTruck] = useState(null);
  const [adding, setAdding] = useState(false);
  const [change, setChange] = useState("");
  const [before, setBefore] = useState(null); // best cost before the last edit
  const run = useRef(null);

  useEffect(() => {
    getOptions().then((o) => {
      setOptions(o);
      setDay((o.days.find((d) => d.source === "amazon") ?? o.days[0]).name);
    }).catch((e) => setError(e.message));
  }, []);

  /** Quick strategies first so the maps fill at once, then the exact one. */
  const plan = useCallback(async (inst) => {
    run.current?.abort();
    const control = new AbortController();
    run.current = control;
    setInstance(inst);
    setPlans({});
    setError("");
    try {
      const all = {};
      for (const [names, label] of [[["nearest", "greedy", "hungarian"], "Planning"], [["lns"], "Searching for better plans"], [["exact"], "Proving the best plan"]]) {
        setPending(label);
        const result = await solve(inst, names, control.signal);
        result.plans.forEach((p) => (all[p.strategy] = p));
        if (control.signal.aborted) return;
        setPlans({ ...all });
      }
      setPending("");
    } catch (e) {
      if (e.name === "AbortError") return;
      setPending("");
      setError(e.message);
    }
  }, []);

  useEffect(() => {
    if (!day) return undefined;
    const control = new AbortController();
    setSelected(null); setTruck(null); setChange(""); setBefore(null);
    getInstance({ day, scenario }, control.signal).then(plan).catch((e) => e.name !== "AbortError" && setError(e.message));
    return () => control.abort();
  }, [day, scenario, plan]);

  const bound = plans.exact?.metrics.lower_bound ?? null;
  const shown = useMemo(() => Object.fromEntries(Object.entries(plans).map(([k, p]) =>
    [k, { ...p, gap: bound ? Math.max(0, 100 * (p.metrics.cost / bound - 1)) : null }])), [plans, bound]);
  const colours = useMemo(() => truckColours(instance?.trucks ?? []), [instance]);
  const best = Object.values(shown).reduce((a, p) => (!a || p.metrics.cost < a.metrics.cost ? p : a), null);

  const edit = (inst) => { setBefore(pending || !best ? null : best.metrics.cost); plan(inst); };
  const pickTruck = (id) => setTruck((t) => (t === id ? null : id));
  const addOrder = ({ lat, lng }) => {
    setAdding(false);
    let n = 1;
    while (instance.orders.some((o) => o.id === `NEW-${n}`)) n += 1;
    const order = { id: `NEW-${n}`, lat, lon: lng, volume_l: 250, ready: 480, due: 1200, close: 1260, service_min: 30,
      drive_min: 0, needs: [], priority: 1, stops: 8, packages: 12, label: "", van: "", matrix_index: null };
    setSelected(order.id);
    edit({ ...instance, orders: [...instance.orders, order] });
  };
  const removeOrder = (id) => { setSelected(null); edit({ ...instance, orders: instance.orders.filter((o) => o.id !== id) }); };
  const tryWhatIf = async (name) => {
    setChange(name);
    if (!name) return;
    try { edit(await applyWhatIf(instance, name)); } catch (e) { setError(e.message); }
  };
  const setCost = (key, value) => setInstance((i) => ({ ...i, config: { ...i.config, [key]: value } }));

  const spec = options?.scenarios.find((s) => s.name === scenario);
  const source = options?.days.find((d) => d.name === day);
  const order = instance?.orders.find((o) => o.id === selected);

  return (
    <>
      <header className="top">
        <h1>Fleet allocation</h1>
        <label>Day
          <select value={day} onChange={(e) => setDay(e.target.value)} disabled={!options}>
            {["amazon", "synthetic"].map((s) => {
              const days = options?.days.filter((d) => d.source === s) ?? [];
              return days.length > 0 && (
                <optgroup key={s} label={s === "amazon" ? "Real Amazon days" : "Synthetic days"}>
                  {days.map((d) => <option key={d.name}>{d.name}</option>)}
                </optgroup>
              );
            })}
          </select>
        </label>
        <label>Scenario
          <select value={scenario} onChange={(e) => setScenario(e.target.value)} disabled={!options}>
            {options?.scenarios.map((s) => <option key={s.name} value={s.name}>{s.label}</option>)}
          </select>
        </label>
        <p className="about">{spec?.about}</p>
      </header>

      <main>
        {error && <p className="error" role="alert">{error}</p>}
        {!instance && !error && <p className="loading">Loading the day…</p>}
        {instance && (
          <>
            <p className="facts" role="status">
              {instance.orders.length} orders, {instance.trucks.length} trucks.{" "}
              {source && (source.source === "amazon"
                ? `Built from ${source.stats.packages} real packages on ${source.stats.vans} Amazon vans.`
                : "Synthetic data.")}{" "}
              {pending ? <span className="busy">{pending}…</span> : best && (
                <b>
                  Cheapest plan: {best.label}, {rupees(best.metrics.cost)}.
                  {before != null && Math.abs(best.metrics.cost - before) >= 0.5 && ` That is ${rupees(Math.abs(best.metrics.cost - before))} ${best.metrics.cost > before ? "more" : "less"} than before your change.`}
                  {before != null && Math.abs(best.metrics.cost - before) < 0.5 && " Your change made no difference to the cost."}
                </b>
              )}
            </p>

            <div className="boards">
              {sides.map((name, i) => {
                const p = shown[name];
                return (
                  <section key={i} className="board" aria-label={`Plan ${i + 1}`}>
                    <div className="sign">
                      <select aria-label={`Strategy for plan ${i + 1}`} value={name}
                        onChange={(e) => setSides(sides.map((s, j) => (j === i ? e.target.value : s)))}>
                        {options.strategies.map((s) => <option key={s.name} value={s.name}>{s.label}</option>)}
                      </select>
                      <strong>{p ? rupees(p.metrics.cost) : "…"}</strong>
                      <span>
                        {p && (p.gap == null ? `${p.metrics.outsourced} outsourced`
                          : p.metrics.status === "optimal" ? "Proven best possible"
                          : p.gap < 0.005 ? "Matches the best possible"
                          : `${shown.exact?.metrics.status === "optimal" ? "" : "At most "}${number(p.gap, 1)}% above the best possible`)}
                      </span>
                    </div>
                    <PlanMap instance={instance} plan={p} colours={colours} selected={selected} truck={truck}
                      onSelect={setSelected} onTruck={pickTruck} onAdd={adding ? addOrder : null} />
                    {p ? <Timeline instance={instance} plan={p} colours={colours} selected={selected} truck={truck}
                      onSelect={setSelected} onTruck={pickTruck} /> : <p className="loading">Planning…</p>}
                  </section>
                );
              })}
            </div>
            <p className="legend">
              <span><i className="dot full" />delivered, coloured by truck</span>
              <span><i className="dot hollow" />outsourced</span>
              <span><i className="depot" />depot</span>
              <span><i className="yard" />truck yard</span>
              <span><i className="lateblock" />starts late</span>
              <span>Select an order or truck to follow it in both plans.</span>
            </p>

            {order && <OrderDetail order={order} plans={sides.filter((s, i) => sides.indexOf(s) === i).map((s) => shown[s]).filter(Boolean)}
              onRemove={removeOrder} onClose={() => setSelected(null)} />}

            <div className="lower">
              <section>
                <h2>All strategies on this day</h2>
                <CompareTable strategies={options.strategies} plans={shown} pending={!!pending} />
              </section>
              <section className="change">
                <h2>Change the day</h2>
                <div className="actions">
                  <button aria-pressed={adding} onClick={() => setAdding(!adding)}>
                    {adding ? "Click a map to place it (cancel)" : "Add an order"}
                  </button>
                  <label>What if…
                    <select value={change} onChange={(e) => tryWhatIf(e.target.value)}>
                      <option value="">Choose a change</option>
                      {options.what_ifs.map((w) => <option key={w.name} value={w.name}>{w.label}</option>)}
                    </select>
                  </label>
                </div>
                {COSTS.map(([key, label, min, max, step, show]) => (
                  <label key={key} className="slider">
                    <span>{label}</span><output>{show(instance.config[key])}</output>
                    <input type="range" min={min} max={max} step={step} value={instance.config[key]}
                      onChange={(e) => setCost(key, Number(e.target.value))} />
                  </label>
                ))}
                <div className="actions">
                  <button className="main" onClick={() => edit(instance)}>Replan with these costs</button>
                  <button onClick={() => { setSelected(null); setChange(""); setBefore(null); getInstance({ day, scenario }).then(plan).catch((e) => setError(e.message)); }}>Reset the day</button>
                </div>
              </section>
            </div>

            {plans.exact && (
              <section>
                <h2>Where the money is</h2>
                <Prices plan={plans.exact} orders={instance.orders} />
              </section>
            )}
          </>
        )}
      </main>
    </>
  );
}
