import L from "leaflet";
import { useEffect, useMemo, useState } from "react";
import { CircleMarker, MapContainer, Marker, Polyline, TileLayer, Tooltip, useMap, useMapEvents } from "react-leaflet";
import { clock, NEEDS } from "./format.js";

function Fit({ points, day }) {
  const map = useMap();
  useEffect(() => {
    if (points.length) map.fitBounds(points, { padding: [28, 28] });
    // Refit only for a new day, so the view stays put while the user edits
  }, [map, day]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

function Clicks({ onAdd }) {
  useMapEvents({ click: (e) => onAdd?.(e.latlng) });
  return null;
}

const tag = (text, colour, dim) =>
  L.divIcon({ className: "", iconSize: [0, 0], html: `<span class="tag${dim ? " dim" : ""}" style="--c:${colour}">${text}</span>` });
const place = (kind) => L.divIcon({ className: "", iconSize: [0, 0], html: `<span class="place ${kind}"></span>` });

export default function PlanMap({ instance, plan, colours, selected, truck, onSelect, onTruck, onAdd }) {
  const [tiles, setTiles] = useState(true);
  const orders = useMemo(() => Object.fromEntries(instance.orders.map((o) => [o.id, o])), [instance]);
  const trucks = useMemo(() => Object.fromEntries(instance.trucks.map((t) => [t.id, t])), [instance]);
  const yards = useMemo(() => [...new Map(instance.trucks.map((t) => [t.yard, t])).values()], [instance]);
  const home = {};
  plan?.routes.forEach((r) => r.stops.forEach((s) => (home[s.order] = { truck: r.truck, stop: s })));
  const at = (o) => [o.lat, o.lon];
  const points = [instance.depot, ...instance.orders.map(at), ...instance.trucks.map(at)];

  return (
    <MapContainer center={instance.depot} zoom={11} zoomSnap={0.25} className={onAdd ? "map adding" : "map"} scrollWheelZoom={false}>
      {tiles && (
        <TileLayer
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          eventHandlers={{ tileerror: () => setTiles(false) }}
        />
      )}
      <Fit points={points} day={instance.name} />
      <Clicks onAdd={onAdd} />
      {plan?.routes.map((r) => {
        const t = trucks[r.truck];
        if (!t) return null;
        const stops = r.stops.map((s) => orders[s.order]).filter(Boolean).map(at);
        const dim = truck && truck !== r.truck;
        const [first] = stops;
        return (
          <span key={r.truck}>
            <Polyline positions={[[t.lat, t.lon], instance.depot]} interactive={false}
              pathOptions={{ color: colours[r.truck], weight: 1.5, dashArray: "3 5", opacity: dim ? 0.1 : 0.6 }} />
            <Polyline positions={[instance.depot, ...stops]} eventHandlers={{ click: () => onTruck(r.truck) }}
              pathOptions={{ color: colours[r.truck], weight: truck === r.truck ? 5 : 3, opacity: dim ? 0.15 : 0.9 }} />
            <Polyline positions={[stops.at(-1), [t.lat, t.lon]]} interactive={false}
              pathOptions={{ color: colours[r.truck], weight: 1.5, dashArray: "3 5", opacity: dim ? 0.1 : 0.6 }} />
            <Marker position={[(instance.depot[0] + 2 * first[0]) / 3, (instance.depot[1] + 2 * first[1]) / 3]}
              icon={tag(r.truck, colours[r.truck], dim)} eventHandlers={{ click: () => onTruck(r.truck) }} />
          </span>
        );
      })}
      {yards.map((t) => (
        <Marker key={t.yard || t.id} position={at(t)} icon={place("yard")}>
          <Tooltip>{t.yard || t.id}: trucks start and end here</Tooltip>
        </Marker>
      ))}
      <Marker position={instance.depot} icon={place("depot")}><Tooltip>Depot: trucks load here</Tooltip></Marker>
      {instance.orders.map((o) => {
        const h = home[o.id];
        const dim = truck && h?.truck !== truck;
        return (
          <CircleMarker key={o.id} center={at(o)} radius={5 + Math.sqrt(o.volume_l) / 5}
            eventHandlers={{ click: (e) => { L.DomEvent.stopPropagation(e); onSelect(o.id); } }}
            pathOptions={{
              color: selected === o.id ? "#10201a" : "#ffffff", weight: selected === o.id ? 3.5 : 2,
              fillColor: h ? colours[h.truck] : "#ffffff", fillOpacity: dim ? 0.25 : 1, opacity: dim ? 0.4 : 1,
              ...(h ? {} : { color: selected === o.id ? "#10201a" : "#4b5751", dashArray: "3 3" }),
            }}>
            <Tooltip>
              <strong>{o.id}</strong> {h ? `${h.truck}, arrives ${clock(h.stop.arrive)}` : plan ? "outsourced" : "not planned yet"}
              <br />{Math.round(o.volume_l)} l, {o.stops} {o.stops === 1 ? "stop" : "stops"}{o.needs.map((n) => `, ${NEEDS[n] ?? n}`)}
            </Tooltip>
          </CircleMarker>
        );
      })}
    </MapContainer>
  );
}
