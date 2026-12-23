"""Build planning days from data/raw/sample into data/processed.

    python data/prepare_days.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from fleet.amazon import days, load  # noqa: E402
from fleet.blocks import build_day  # noqa: E402
from fleet.scenarios import save_day  # noqa: E402

SAMPLE = ROOT / "data" / "raw" / "sample"

for (station, date), ids in sorted(days(SAMPLE).items()):
    day = build_day(load(SAMPLE, ids), f"{station}-{date}", "amazon")
    save_day(day)
    print(day.name, day.stats, f"travel estimate {day.travel.base_min:.1f} + {day.travel.per_km:.2f}/km min")
