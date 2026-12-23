export const rupees = (x) => (x == null ? "–" : `${x < 0 ? "−" : ""}₹${Math.abs(Math.round(x)).toLocaleString("en-IN")}`);
export const clock = (m) => {
  const t = Math.round(m);
  return `${String(Math.floor(t / 60) % 24).padStart(2, "0")}:${String(t % 60).padStart(2, "0")}`;
};
export const number = (x, digits = 0) =>
  x == null ? "–" : x.toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: digits });

// Fixed order, one per truck; the colour stays with the truck in every view.
// Trucks beyond eight share grey. Every route also carries its truck's name.
const HUES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
export const truckColours = (trucks) => Object.fromEntries(trucks.map((t, i) => [t.id, HUES[i] ?? "#7a8480"]));

export const NEEDS = { reefer: "Refrigerated", liftgate: "Tail-lift" };
export const PRIORITY = { 1: "Normal", 2: "Important", 3: "Critical" };
