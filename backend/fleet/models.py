"""Domain model: resources (trucks), requests (orders) and assignments (plans).

Plain dataclasses, so the engine has no web dependency. FastAPI validates the same
classes, so each concept is defined once.
Units: minutes after local midnight, litres, rupees.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite

CAPABILITIES = ("reefer", "liftgate")


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


@dataclass
class Truck:
    id: str
    lat: float  # where the truck starts and ends its day
    lon: float
    capacity_l: float
    shift_start: float
    shift_end: float
    fixed_cost: float
    cost_per_min: float  # per driving minute
    capabilities: list[str] = field(default_factory=list)
    max_stops: int = 7
    kind: str = "van"
    yard: str = ""

    def __post_init__(self) -> None:
        _require(isfinite(self.capacity_l) and self.capacity_l > 0, f"{self.id}: capacity must be positive")
        _require(self.shift_end > self.shift_start, f"{self.id}: shift ends before it starts")
        _require(1 <= self.max_stops <= 30, f"{self.id}: max_stops must be 1-30")
        _require(self.fixed_cost >= 0 and self.cost_per_min >= 0, f"{self.id}: costs cannot be negative")

    @property
    def class_key(self) -> tuple:
        """Trucks with equal keys are interchangeable to the optimizer."""
        return (self.lat, self.lon, self.capacity_l, self.shift_start, self.shift_end, self.fixed_cost,
                self.cost_per_min, tuple(sorted(self.capabilities)), self.max_stops)


@dataclass
class Order:
    id: str
    lat: float
    lon: float
    volume_l: float
    ready: float  # receiving opens; an early truck waits
    due: float  # promised time; later is allowed but costs money
    close: float  # receiving closes; hard limit
    service_min: float  # total time on site, including driving inside the block
    drive_min: float = 0.0  # the driving part of service_min; costs money like any driving
    needs: list[str] = field(default_factory=list)
    priority: int = 1  # 1 normal, 2 important, 3 critical
    stops: int = 1  # customer stops inside the block
    packages: int = 1
    label: str = ""
    van: str = ""  # Amazon route the block came from
    matrix_index: int | None = None  # row in Travel.minutes; None = estimate from coordinates

    def __post_init__(self) -> None:
        _require(isfinite(self.volume_l) and self.volume_l > 0, f"{self.id}: volume must be positive")
        _require(self.ready <= self.due <= self.close, f"{self.id}: needs ready <= due <= close")
        _require(self.priority in (1, 2, 3), f"{self.id}: priority must be 1, 2 or 3")
        _require(0 <= self.drive_min <= self.service_min and self.service_min > 0,
                 f"{self.id}: needs 0 <= drive_min <= service_min and service_min > 0")


@dataclass
class Travel:
    """Travel minutes between known places, plus a fitted line for anything added later."""

    base_min: float = 3.0  # estimate = base + per_km * straight-line km
    per_km: float = 1.9
    minutes: list[list[float]] = field(default_factory=list)  # row/column 0 is the depot

    def __post_init__(self) -> None:
        _require(self.base_min >= 0 and self.per_km > 0, "travel estimate must be positive")
        _require(all(len(r) == len(self.minutes) for r in self.minutes), "travel matrix must be square")


@dataclass
class Config:
    """Cost and planning assumptions; all adjustable from the UI."""

    travel_buffer: float = 1.0  # >1 plans with slower travel than expected
    load_min: float = 15.0  # loading at the depot before the first delivery
    late_per_min: float = 4.0  # rupees, times priority multiplier
    outsource_base: float = 400.0
    outsource_per_stop: float = 25.0
    outsource_per_l: float = 1.0
    drive_cost_factor: float = 1.0  # scales every truck's rupees per minute (fuel price)
    priority_multiplier: list[float] = field(default_factory=lambda: [1.0, 1.5, 2.5])

    def __post_init__(self) -> None:
        _require(0 < self.travel_buffer <= 5, "travel buffer must be between 0 and 5")
        _require(len(self.priority_multiplier) == 3, "need three priority multipliers")
        _require(min(self.load_min, self.late_per_min, self.outsource_base, self.outsource_per_stop, self.outsource_per_l,
                     self.drive_cost_factor, *self.priority_multiplier) >= 0, "costs cannot be negative")


@dataclass
class Instance:
    trucks: list[Truck]
    orders: list[Order]
    depot: tuple[float, float]
    travel: Travel = field(default_factory=Travel)
    config: Config = field(default_factory=Config)
    name: str = "custom"
    source: str = "synthetic"  # synthetic | amazon

    def __post_init__(self) -> None:
        for label, items in (("truck", self.trucks), ("order", self.orders)):
            ids = [x.id for x in items]
            _require(len(ids) == len(set(ids)), f"duplicate {label} id")
        for o in self.orders:
            _require(o.matrix_index is None or 1 <= o.matrix_index < len(self.travel.minutes),
                     f"{o.id}: matrix_index out of range")


@dataclass
class Plan:
    """Truck index -> ordered order indices. Orders that appear nowhere are outsourced."""

    routes: dict[int, list[int]]
    strategy: str = ""
    runtime_s: float = 0.0
    lower_bound: float | None = None
    status: str = "heuristic"  # heuristic | optimal | bounded
    order_prices: dict[int, float] | None = None  # shadow price per order
    class_prices: list[dict] | None = None  # shadow price per truck class
    trace: dict = field(default_factory=dict)

    def served(self) -> set[int]:
        return {o for route in self.routes.values() for o in route}
