"""Read the Amazon Last Mile files.

The files are single JSON objects of up to a few GB. Route IDs appear only as
top-level keys, so we split on them and parse one route at a time.
"""
from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

MARK = b'"RouteID_'
FILES = {"route": "route_data.json", "packages": "package_data.json", "travel": "travel_times.json"}


def iter_routes(path: Path, wanted: set[str] | None = None, chunk: int = 1 << 22) -> Iterator[tuple[str, dict]]:
    """Yield (route_id, record). Records not in `wanted` are skipped without parsing."""
    left = None if wanted is None else set(wanted)

    def parse(segment: bytes):
        cut = segment.index(b'"')
        route_id = "RouteID_" + segment[:cut].decode()
        if left is not None:
            if route_id not in left:
                return None
            left.discard(route_id)
        body = segment[segment.index(b"{", cut):].decode()
        return route_id, json.JSONDecoder().raw_decode(body)[0]

    with open(path, "rb") as f:
        buffer, started = b"", False
        while True:
            data = f.read(chunk)
            buffer += data
            parts = buffer.split(MARK)
            if not started and len(parts) > 1:
                parts, started = parts[1:], True
            if started:
                # The last part may be incomplete until the next chunk or end of file
                done, buffer = (parts, b"") if not data else (parts[:-1], parts[-1])
                for segment in done:
                    if (item := parse(segment)) is not None:
                        yield item
                        if left is not None and not left:
                            return
                buffer = buffer if data else b""
            if not data:
                return


def days(raw: Path) -> dict[tuple[str, str], list[str]]:
    """Routes grouped by (station, date)."""
    out = defaultdict(list)
    for route_id, r in iter_routes(raw / FILES["route"]):
        out[r["station_code"], r["date_YYYY_MM_DD"]].append(route_id)
    return dict(out)


def load(raw: Path, route_ids: list[str]) -> dict[str, dict]:
    """Merge the three files for the chosen routes: {id: {route, packages, travel}}."""
    wanted, out = set(route_ids), {r: {} for r in route_ids}
    for key, name in FILES.items():
        for route_id, record in iter_routes(raw / name, wanted):
            out[route_id][key] = record
    incomplete = [r for r, v in out.items() if len(v) != len(FILES)]
    if incomplete:
        raise ValueError(f"missing records for {incomplete}")
    return out
