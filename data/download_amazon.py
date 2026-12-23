"""Download the Amazon Last Mile files into data/raw. Standard library only.

    python data/download_amazon.py            # the three files the loader needs
    python data/download_amazon.py --sizes    # just show how big they are

Licence: CC BY-NC 4.0. Do not redistribute the files.
"""
import argparse
import shutil
import urllib.request
from pathlib import Path

BASE = ("https://amazon-last-mile-challenges.s3.us-west-2.amazonaws.com/"
        "almrrc2021/almrrc2021-data-training/model_build_inputs/")
FILES = ("route_data.json", "package_data.json", "travel_times.json")
RAW = Path(__file__).parent / "raw"


def size(name: str) -> int:
    with urllib.request.urlopen(urllib.request.Request(BASE + name, method="HEAD")) as r:
        return int(r.headers["Content-Length"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", action="store_true")
    args = parser.parse_args()
    RAW.mkdir(exist_ok=True)
    for name in FILES:
        expected, target = size(name), RAW / name
        print(f"{name}: {expected / 1e6:,.0f} MB")
        if args.sizes or (target.exists() and target.stat().st_size == expected):
            continue
        # Write to a temporary name so an interrupted download is never mistaken for a full one
        part = target.with_suffix(".part")
        with urllib.request.urlopen(BASE + name) as src, open(part, "wb") as dst:
            shutil.copyfileobj(src, dst, 1 << 20)
        if part.stat().st_size != expected:
            raise SystemExit(f"{name}: incomplete download, run again")
        part.replace(target)


if __name__ == "__main__":
    main()
