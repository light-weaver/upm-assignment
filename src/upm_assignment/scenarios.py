"""Scenario and sensitivity runs built on top of the base model.

Every scenario is produced by deriving a new :class:`~upm_assignment.data.Case`
and sending it through the same :func:`~upm_assignment.model.solve`, so nothing
about the optimisation differs between the base case and a sensitivity run.
"""

from __future__ import annotations

from dataclasses import dataclass

import polars as pl

from upm_assignment.data import (
    KAINUU,
    Case,
    scale_availability,
    set_min_softwood,
)
from upm_assignment.model import Solution, solve

KAINUU_DOWNSIDE = 0.70  # the brief's "30% lower availability" scenario


@dataclass(frozen=True)
class ScenarioComparison:
    """A scenario set beside the base case, with the reallocation that links them."""

    base: Solution
    scenario: Solution

    @property
    def cost_delta(self) -> float:
        """EUR 1,000."""
        return self.scenario.total_cost - self.base.total_cost

    @property
    def cost_delta_pct(self) -> float:
        return 100.0 * self.cost_delta / self.base.total_cost

    @property
    def unit_cost_delta(self) -> float:
        """EUR/m3 across the whole delivered volume."""
        return self.scenario.avg_delivered_cost - self.base.avg_delivered_cost

    def reallocation(self, threshold: float = 1e-6) -> pl.DataFrame:
        """Which routes gain and lose volume between the two plans.

        This is the part worth showing management: the headline cost change is one
        number, but the plan change is what procurement has to actually execute.
        """
        rows = []
        for key in sorted(self.base.allocation):
            before = self.base.allocation[key]
            after = self.scenario.allocation[key]
            if abs(after - before) > threshold:
                rows.append(
                    {
                        "source": key[0],
                        "mill": key[1],
                        "base": before,
                        "scenario": after,
                        "change": after - before,
                    }
                )
        return pl.DataFrame(
            rows,
            schema={
                "source": pl.String,
                "mill": pl.String,
                "base": pl.Float64,
                "scenario": pl.Float64,
                "change": pl.Float64,
            },
        ).sort("change")


def kainuu_downside(
    base: Solution, factor: float = KAINUU_DOWNSIDE
) -> ScenarioComparison:
    """The brief's scenario: Kainuu availability 30% below the base figure."""
    case = scale_availability(
        base.case, KAINUU, factor, f"{KAINUU} availability {factor:.0%} of base"
    )
    return ScenarioComparison(base=base, scenario=solve(case, with_flexibility=True))


def availability_sweep(
    case: Case, region: str = KAINUU, steps: int = 45
) -> pl.DataFrame:
    """Total cost as one region's availability varies from zero to its base level.

    The curve is piecewise linear; each slope segment is the marginal value of that
    region's wood, and each kink is a point where the plan restructures. That makes
    it the direct answer to "how far can this fall before the recommendation
    changes", rather than a single point estimate.
    """
    base_available = case.available[region]
    rows = []
    for i in range(steps + 1):
        volume = base_available * i / steps
        scenario = scale_availability(
            case,
            region,
            volume / base_available if base_available else 0.0,
            f"{region}={volume:.0f}",
        )
        solution = solve(scenario)
        rows.append(
            {
                "available": volume,
                "share_of_base": volume / base_available,
                "total_cost": solution.total_cost,
                "avg_unit_cost": solution.avg_delivered_cost,
                "region_used": solution.source_usage()[region],
            }
        )
    return pl.DataFrame(rows)


def softwood_floor_sweep(
    case: Case, mill: str, lo: float, hi: float, steps: int = 20
) -> pl.DataFrame:
    """Total cost as one mill's minimum softwood share varies.

    Prices the quality specification. Where the curve is flat the floor is free --
    the cheapest plan already exceeds it -- and the point where it starts to rise is
    the share at which quality begins to cost money.
    """
    rows = []
    for i in range(steps + 1):
        floor = lo + (hi - lo) * i / steps
        scenario = set_min_softwood(case, mill, floor, f"{mill} floor {floor:.3f}")
        try:
            solution = solve(scenario)
        except RuntimeError:
            rows.append({"floor": floor, "total_cost": None, "feasible": False})
            continue
        rows.append(
            {"floor": floor, "total_cost": solution.total_cost, "feasible": True}
        )
    return pl.DataFrame(
        rows,
        schema={"floor": pl.Float64, "total_cost": pl.Float64, "feasible": pl.Boolean},
    )


def max_feasible_floor(case: Case, mill: str, iterations: int = 40) -> float:
    """The highest softwood share this supply base can deliver to a mill at all.

    Found by bisection on feasibility. Beyond this point the answer to a tighter
    specification is not "more expensive" but "impossible", which is a different
    conversation to have with a mill -- and a limit the cost curve alone does not
    show.
    """
    lo, hi = case.min_softwood[mill], 1.0
    for _ in range(iterations):
        mid = (lo + hi) / 2
        try:
            solve(set_min_softwood(case, mill, mid, f"{mill} floor {mid:.4f}"))
        except RuntimeError:
            hi = mid
        else:
            lo = mid
    return lo


def binding_constraints(solution: Solution, tol: float = 1e-6) -> pl.DataFrame:
    """Every constraint that is actually tight, with what relaxing it is worth.

    Marginal values are in EUR per m3 of the constrained quantity -- which is not
    the same quantity in every row. For a route or a region it is a cubic metre of
    wood (a route dual of 2.5 means one more m3 of capacity on that lane saves
    EUR 2.50); for a softwood floor it is a cubic metre of softwood *content*.
    """
    case = solution.case
    rows: list[dict[str, object]] = []

    usage = solution.source_usage()
    for region, used in usage.items():
        limit = case.available[region]
        if used > limit - tol:
            rows.append(
                {
                    "kind": "Region availability",
                    "name": region,
                    "level": used,
                    "limit": limit,
                    "marginal_value": solution.source_duals[region],
                }
            )

    for (s, m), volume in solution.allocation.items():
        limit = case.capacity[s, m]
        if volume > limit - tol:
            rows.append(
                {
                    "kind": "Route capacity",
                    "name": f"{s} -> {m}",
                    "level": volume,
                    "limit": limit,
                    "marginal_value": solution.route_duals[s, m],
                }
            )

    shares = solution.mill_softwood_share()
    for mill, share in shares.items():
        floor = case.min_softwood[mill]
        if share < floor + tol:
            rows.append(
                {
                    "kind": "Softwood floor",
                    "name": mill,
                    "level": share,
                    "limit": floor,
                    "marginal_value": solution.softwood_duals[mill],
                }
            )

    return pl.DataFrame(
        rows,
        schema={
            "kind": pl.String,
            "name": pl.String,
            "level": pl.Float64,
            "limit": pl.Float64,
            "marginal_value": pl.Float64,
        },
    ).sort("marginal_value", descending=True)


def allocation_matrix(solution: Solution) -> pl.DataFrame:
    """The plan as a source x mill table, with each region's utilisation."""
    case = solution.case
    usage = solution.source_usage()
    rows = []
    for s in case.source_names:
        row: dict[str, object] = {"source": s}
        for m in case.mill_names:
            row[m] = solution.allocation[s, m]
        row["total"] = usage[s]
        row["available"] = case.available[s]
        row["utilisation"] = usage[s] / case.available[s] if case.available[s] else 0.0
        rows.append(row)
    return pl.DataFrame(rows)


def mill_summary(solution: Solution) -> pl.DataFrame:
    """Per-mill volume, cost and realised versus required softwood share."""
    case = solution.case
    shares = solution.mill_softwood_share()
    rows = []
    for m in case.mill_names:
        volume = sum(v for (_, mill), v in solution.allocation.items() if mill == m)
        cost = sum(
            case.delivered_cost[s, mill] * v
            for (s, mill), v in solution.allocation.items()
            if mill == m
        )
        rows.append(
            {
                "mill": m,
                "volume": volume,
                "cost": cost,
                "unit_cost": cost / volume if volume else 0.0,
                "softwood_required": case.min_softwood[m],
                "softwood_realised": shares[m],
                "softwood_headroom": shares[m] - case.min_softwood[m],
            }
        )
    return pl.DataFrame(rows)
