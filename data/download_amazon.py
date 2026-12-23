"""Download the Amazon Last Mile data the project needs into data/raw.

    python data/download_amazon.py            # a few complete delivery days (small)
    python data/download_amazon.py --full     # all three files (very large)
    python data/download_amazon.py --local    # cut the sample from full files already in data/raw

Only the Python standard library is used. Licence: CC BY-NC 4.0, do not redistribute.

How the small mode works: the three files list the same routes in the same order.
The route file is downloaded whole, so a route's place in it says roughly where to
look in the two big files; a few short range requests correct the guess. That
fetches tens of MB instead of gigabytes.
"""
from __future__ import annotations

import argparse
import bisect
import json
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))
from fleet.amazon import FILES, MARK, iter_routes  # noqa: E402

BASE = ("https://amazon-last-mile-challenges.s3.us-west-2.amazonaws.com/"
        "almrrc2021/almrrc2021-data-training/model_build_inputs/")
RAW = ROOT / "raw"
STEP = 1 << 16


class RemoteFile:
    def __init__(self, url: str, order: list[str]):
        self.url = url
        self.rank = {r: i for i, r in enumerate(order)}
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD")) as r:
            self.size = int(r.headers["Content-Length"])
        self.seen: dict[int, int] = {-1: 0, len(order): self.size}  # route rank -> byte offset
        self.bytes_read = 0

    def read(self, start: int, length: int) -> bytes:
        end = min(self.size, start + length) - 1
        request = urllib.request.Request(self.url, headers={"Range": f"bytes={start}-{end}"})
        with urllib.request.urlopen(request, timeout=60) as r:
            data = r.read()
        self.bytes_read += len(data)
        return data

    def next_marker(self, offset: int) -> tuple[str | None, int]:
        """First route ID at or after a byte offset."""
        buffer, start = b"", offset
        while start + len(buffer) < self.size:
            buffer += self.read(start + len(buffer), STEP)
            at = buffer.find(MARK)
            if at >= 0 and (end := buffer.find(b'"', at + 1)) > 0:
                return buffer[at + 1:end].decode(), start + at
        return None, self.size

    def fetch(self, route_id: str) -> dict:
        if route_id not in self.rank:
            raise LookupError(f"{route_id} is not in the route file")
        target = self.rank[route_id]
        for attempt in range(200):
            known = sorted(self.seen)
            i = bisect.bisect_left(known, target)
            hi = known[min(i, len(known) - 1)]
            lo = known[max(i - 1, 0)]
            a, b = self.seen[lo], self.seen[hi]
            if hi == target:
                return self.record(b, route_id)
            # Estimating alone can creep one record at a time, so every third step halves the range
            share = 0.5 if attempt % 3 == 2 else (target - lo) / (hi - lo)
            guess = int(a + share * (b - a)) - STEP // 2
            guess = max(a + (1 if a else 0), min(guess, b - 1))
            found, offset = self.next_marker(guess)
            if found is None or offset >= b:  # nothing between the guess and hi: scan from lo
                found, offset = self.next_marker(a + (1 if a else 0))
                if found is None or offset >= b:
                    break
            if found == route_id:
                return self.record(offset, route_id)
            self.seen[self.rank[found]] = offset
        raise LookupError(f"{route_id} not found where the route file says it should be. Use --full.")

    def record(self, offset: int, route_id: str) -> dict:
        buffer, body = b"", len(MARK)
        while True:
            chunk = self.read(offset + len(buffer), STEP * 4)
            buffer += chunk
            if buffer.find(MARK, body) >= 0 or not chunk or offset + len(buffer) >= self.size:
                text = buffer[buffer.index(b"{"):].decode(errors="ignore")
                return json.JSONDecoder().raw_decode(text)[0]


def download(name: str) -> Path:
    """Whole file, resuming a partial one (curl's or ours)."""
    target, remote = RAW / name, RemoteFile(BASE + name)
    have = target.stat().st_size if target.exists() else 0
    if have < remote.size:
        print(f"{name}: {have / 1e6:,.0f} of {remote.size / 1e6:,.0f} MB present, fetching the rest", flush=True)
        request = urllib.request.Request(BASE + name, headers={"Range": f"bytes={have}-"})
        with urllib.request.urlopen(request) as src, open(target, "ab") as dst:
            shutil.copyfileobj(src, dst, 1 << 18)
    return target


def choose_days(route_file: Path, vans: int, per_metro: int) -> list[tuple[str, str, list[str]]]:
    """Station-days with enough well-rated routes, spread across the five metros.

    Rule fixed in advance so days are not picked for flattering results: for each
    metro take the first qualifying station-days in date order, and in each the
    first `vans` route IDs.
    """
    groups: dict[tuple[str, str], list[str]] = {}
    for route_id, r in iter_routes(route_file):
        if r["route_score"] == "High":
            groups.setdefault((r["station_code"], r["date_YYYY_MM_DD"]), []).append(route_id)
    chosen, count = [], {}
    for (station, date), ids in sorted(groups.items(), key=lambda x: (x[0][1], x[0][0])):
        metro = station[:3]
        if len(ids) >= vans and count.get(metro, 0) < per_metro:
            count[metro] = count.get(metro, 0) + 1
            chosen.append((station, date, sorted(ids)[:vans]))
    return chosen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--vans", type=int, default=3, help="Amazon routes combined into one day")
    parser.add_argument("--per-metro", type=int, default=2)
    args = parser.parse_args()
    RAW.mkdir(exist_ok=True)
    route_file = RAW / FILES["route"] if args.local else download(FILES["route"])
    if args.full:
        for name in (FILES["packages"], FILES["travel"]):
            download(name)
        return
    chosen = choose_days(route_file, args.vans, args.per_metro)
    wanted = [r for _, _, ids in chosen for r in ids]
    print(f"{len(chosen)} days, {len(wanted)} routes")
    sample = RAW / "sample"
    sample.mkdir(exist_ok=True)
    routes = dict(iter_routes(route_file))
    order = list(routes)
    (sample / FILES["route"]).write_text(json.dumps({r: routes[r] for r in sorted(wanted)}))
    for name in (FILES["packages"], FILES["travel"]):
        if args.local:
            records = dict(iter_routes(RAW / name, set(wanted)))
            if len(records) != len(wanted):
                raise SystemExit(f"{name}: only {len(records)} of {len(wanted)} routes found; is it complete?")
            (sample / name).write_text(json.dumps(records))
            continue
        remote, records = RemoteFile(BASE + name, order), {}
        for i, route_id in enumerate(sorted(wanted), 1):
            records[route_id] = remote.fetch(route_id)
            print(f"\r{name}: {i}/{len(wanted)} routes, {remote.bytes_read / 1e6:.0f} MB read", end="", flush=True)
        print()
        (sample / name).write_text(json.dumps(records))
    print(f"Done: {sample}")


if __name__ == "__main__":
    main()
