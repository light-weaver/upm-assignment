"""Loading and validation of the wood sourcing case workbook.

All volumes are in 1,000 m3 and all costs in EUR/m3, so a volume multiplied by a
unit cost gives a result in EUR 1,000. That convention is preserved everywhere in
this package; only the reporting layer converts to millions.
"""

from __future__ import annotations

import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path

import polars as pl

DEFAULT_WORKBOOK = (
    Path(__file__).resolve().parents[2]
    / "assignmentdetails"
    / "wood_sourcing_case_data.xlsx"
)

KAINUU = "Kainuu"


@dataclass(frozen=True)
class Case:
    """One fully specified instance of the allocation problem.

    Scenarios are produced by deriving a new ``Case`` (see :func:`scale_availability`)
    rather than by tweaking the optimisation model, so every scenario is solved by
    exactly the same code path as the base case.
    """

    sources: pl.DataFrame  # region, available, proc_cost, softwood
    mills: pl.DataFrame  # mill, demand, min_softwood
    routes: pl.DataFrame  # source, mill, transport_cost, capacity, delivered_cost
    label: str = "Base case"

    @property
    def source_names(self) -> list[str]:
        return self.sources["region"].to_list()

    @property
    def mill_names(self) -> list[str]:
        return self.mills["mill"].to_list()

    @property
    def available(self) -> dict[str, float]:
        return dict(zip(self.sources["region"], self.sources["available"], strict=True))

    @property
    def proc_cost(self) -> dict[str, float]:
        return dict(zip(self.sources["region"], self.sources["proc_cost"], strict=True))

    @property
    def softwood(self) -> dict[str, float]:
        return dict(zip(self.sources["region"], self.sources["softwood"], strict=True))

    @property
    def demand(self) -> dict[str, float]:
        return dict(zip(self.mills["mill"], self.mills["demand"], strict=True))

    @property
    def min_softwood(self) -> dict[str, float]:
        return dict(zip(self.mills["mill"], self.mills["min_softwood"], strict=True))

    @property
    def capacity(self) -> dict[tuple[str, str], float]:
        return {
            (s, m): c
            for s, m, c in zip(
                self.routes["source"],
                self.routes["mill"],
                self.routes["capacity"],
                strict=True,
            )
        }

    @property
    def delivered_cost(self) -> dict[tuple[str, str], float]:
        return {
            (s, m): c
            for s, m, c in zip(
                self.routes["source"],
                self.routes["mill"],
                self.routes["delivered_cost"],
                strict=True,
            )
        }


def as_float(value: object) -> float:
    """Narrow a polars aggregate (``Series.min()`` and friends) to a plain float.

    Those aggregates are typed as a wide union including ``None``, because in
    general a column may be empty or non-numeric. Here they never are -- but the
    guard is real rather than a cast, so a genuinely empty column fails loudly at
    the point of the mistake instead of propagating a ``nan`` into a chart axis.
    """
    if not isinstance(value, int | float):
        raise TypeError(f"expected a numeric aggregate, got {type(value).__name__}")
    return float(value)


@contextmanager
def _quiet_excel_reader() -> Iterator[None]:
    """Silence a FutureWarning polars raises inside its own xlsx -> arrow path.

    It concerns polars 2.0 return types for ``from_arrow`` and is not actionable
    from here; suppressing it narrowly beats a global warnings filter.
    """
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore", message=".*from_arrow.*", category=FutureWarning
        )
        yield


def load_case(path: Path | str = DEFAULT_WORKBOOK) -> Case:
    """Read the three data sheets, normalise column names, and validate."""
    path = Path(path)
    with _quiet_excel_reader():
        sources = pl.read_excel(path, sheet_name="Sources").rename(
            {
                "Source region": "region",
                "Available volume (1,000 m³)": "available",
                "Procurement cost (€/m³)": "proc_cost",
                "Softwood share": "softwood",
            }
        )
        mills = pl.read_excel(path, sheet_name="Mills").rename(
            {
                "Mill": "mill",
                "Required volume (1,000 m³)": "demand",
                "Minimum softwood share": "min_softwood",
            }
        )
        routes = pl.read_excel(path, sheet_name="Routes").rename(
            {
                "Source region": "source",
                "Mill": "mill",
                "Transport cost (€/m³)": "transport_cost",
                "Route capacity (1,000 m³)": "capacity",
                "Delivered unit cost (€/m³)": "delivered_cost",
            }
        )
    case = Case(sources=sources, mills=mills, routes=routes)
    validate(case)
    return case


def validate(case: Case) -> None:
    """Assert the data integrity properties the model relies on.

    The workbook supplies a pre-computed delivered unit cost. Rather than trusting
    it, we check it against procurement + transport for all 24 rows.
    """
    sources, mills, routes = case.sources, case.mills, case.routes

    if sources["region"].n_unique() != sources.height:
        raise ValueError("duplicate source regions")
    if mills["mill"].n_unique() != mills.height:
        raise ValueError("duplicate mills")

    expected_routes = sources.height * mills.height
    if routes.height != expected_routes:
        raise ValueError(f"expected {expected_routes} routes, found {routes.height}")
    if set(routes["source"]) != set(sources["region"]):
        raise ValueError("route sources do not match the Sources sheet")
    if set(routes["mill"]) != set(mills["mill"]):
        raise ValueError("route mills do not match the Mills sheet")

    for frame, cols in (
        (sources, ["available", "proc_cost"]),
        (mills, ["demand"]),
        (routes, ["transport_cost", "capacity", "delivered_cost"]),
    ):
        for col in cols:
            if frame[col].min() < 0:  # pyrefly: ignore[unsupported-operation]
                raise ValueError(f"negative values in {col}")

    for frame, col in ((sources, "softwood"), (mills, "min_softwood")):
        series = frame[col]
        if series.min() < 0 or series.max() > 1:  # pyrefly: ignore[unsupported-operation]
            raise ValueError(f"{col} outside [0, 1]")

    recomputed = (
        routes.join(
            sources.select("region", "proc_cost"), left_on="source", right_on="region"
        )
        .with_columns(check=pl.col("proc_cost") + pl.col("transport_cost"))
        .filter((pl.col("check") - pl.col("delivered_cost")).abs() > 1e-9)
    )
    if recomputed.height:
        raise ValueError(
            f"delivered cost != procurement + transport on {recomputed.height} route(s)"
        )


def scale_availability(case: Case, region: str, factor: float, label: str) -> Case:
    """Derive a scenario in which one region's available volume is scaled."""
    if region not in case.source_names:
        raise ValueError(f"unknown region {region!r}")
    sources = case.sources.with_columns(
        available=pl.when(pl.col("region") == region)
        .then(pl.col("available") * factor)
        .otherwise(pl.col("available"))
    )
    return replace(case, sources=sources, label=label)


def bump_capacity(case: Case, source: str, mill: str, delta: float, label: str) -> Case:
    """Derive a scenario with one route's capacity changed by ``delta``."""
    routes = case.routes.with_columns(
        capacity=pl.when((pl.col("source") == source) & (pl.col("mill") == mill))
        .then(pl.col("capacity") + delta)
        .otherwise(pl.col("capacity"))
    )
    return replace(case, routes=routes, label=label)


def set_min_softwood(case: Case, mill: str, value: float, label: str) -> Case:
    """Derive a scenario in which one mill's softwood floor is changed."""
    if mill not in case.mill_names:
        raise ValueError(f"unknown mill {mill!r}")
    mills = case.mills.with_columns(
        min_softwood=pl.when(pl.col("mill") == mill)
        .then(pl.lit(value))
        .otherwise(pl.col("min_softwood"))
    )
    return replace(case, mills=mills, label=label)


def feasibility_headroom(case: Case) -> dict[str, float]:
    """Aggregate slack in the two resources that can make the problem infeasible.

    This is a necessary-but-not-sufficient check that ignores route capacity; it
    exists to frame the story ("how tight is this problem?"), not to prove
    feasibility. The solver does that.
    """
    total_supply = float(case.sources["available"].sum())
    total_demand = float(case.mills["demand"].sum())
    softwood_supply = float(
        (case.sources["available"] * case.sources["softwood"]).sum()
    )
    softwood_demand = float((case.mills["demand"] * case.mills["min_softwood"]).sum())
    return {
        "total_supply": total_supply,
        "total_demand": total_demand,
        "volume_headroom": total_supply - total_demand,
        "softwood_supply": softwood_supply,
        "softwood_demand": softwood_demand,
        "softwood_headroom": softwood_supply - softwood_demand,
    }
