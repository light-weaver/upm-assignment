"""Reproduce the whole analysis: solve, verify, and write every table and figure.

    uv run python run_analysis.py

Writes to outputs/. Every number quoted in SUMMARY.md comes from a file this
script produces; nothing is transcribed by hand.
"""

from __future__ import annotations

import json
from pathlib import Path

import polars as pl

from upm_assignment.data import KAINUU, as_float, feasibility_headroom, load_case
from upm_assignment.model import (
    alternative_optima,
    softwood_cost_per_point,
    solve,
    verify_marginals,
)
from upm_assignment.report import (
    apply_style,
    figure_allocation,
    figure_binding,
    figure_kainuu_sweep,
    figure_softwood_floors,
    write_tables,
)
from upm_assignment.scenarios import (
    KAINUU_DOWNSIDE,
    availability_sweep,
    binding_constraints,
    kainuu_downside,
    max_feasible_floor,
    mill_summary,
    softwood_floor_sweep,
)

OUTDIR = Path(__file__).parent / "outputs"
FLOOR_RANGES = {
    "Mill North": (0.60, 0.80),
    "Mill Central": (0.50, 0.75),
    "Mill South": (0.40, 0.65),
}


def main() -> None:
    OUTDIR.mkdir(exist_ok=True)
    apply_style()

    case = load_case()
    headroom = feasibility_headroom(case)
    print(
        f"Supply {headroom['total_supply']:,.0f} vs demand {headroom['total_demand']:,.0f} "
        f"(headroom {headroom['volume_headroom']:,.0f}); softwood headroom "
        f"{headroom['softwood_headroom']:,.0f}"
    )

    base = solve(case, with_flexibility=True)
    print(
        f"Base optimum: EUR {base.total_cost / 1000:,.3f}M "
        f"({base.avg_delivered_cost:.2f}/m3 delivered)"
    )

    # Independent re-derivation of every shadow price; raises on any mismatch.
    checks = verify_marginals(base)
    print(f"Verified {len(checks)} shadow prices by finite difference")
    pl.DataFrame(checks).write_csv(OUTDIR / "marginal_verification.csv")

    ties = alternative_optima(base)
    if ties:
        print(
            f"Alternative optima on {len(ties)} route(s): "
            + ", ".join(f"{s}->{m}" for s, m in ties)
        )

    comparison = kainuu_downside(base)
    print(
        f"Kainuu {KAINUU_DOWNSIDE:.0%} scenario: "
        f"EUR {comparison.scenario.total_cost / 1000:,.3f}M "
        f"({comparison.cost_delta:+,.0f}k, {comparison.cost_delta_pct:+.2f}%)"
    )

    mill_summary(base).write_csv(OUTDIR / "mill_summary_base.csv")
    mill_summary(comparison.scenario).write_csv(
        OUTDIR / "mill_summary_kainuu_downside.csv"
    )
    write_tables(base, comparison, OUTDIR)

    sweep = availability_sweep(case, KAINUU, steps=44)
    sweep.write_csv(OUTDIR / "kainuu_availability_sweep.csv")

    floor_sweeps = {
        mill: softwood_floor_sweep(case, mill, lo, hi, steps=20)
        for mill, (lo, hi) in FLOOR_RANGES.items()
    }
    for mill, frame in floor_sweeps.items():
        frame.write_csv(OUTDIR / f"softwood_floor_{mill.split()[-1].lower()}.csv")

    figure_allocation(base, OUTDIR / "fig_allocation.png")
    figure_kainuu_sweep(
        sweep,
        case.available[KAINUU],
        case.available[KAINUU] * KAINUU_DOWNSIDE,
        OUTDIR / "fig_kainuu_sweep.png",
    )
    figure_binding(base, OUTDIR / "fig_binding.png")
    figure_softwood_floors(
        floor_sweeps,
        base.total_cost,
        case.min_softwood,
        OUTDIR / "fig_softwood_floors.png",
    )

    headline = {
        "base_total_cost_keur": base.total_cost,
        "base_avg_unit_cost_eur_m3": base.avg_delivered_cost,
        "scenario_total_cost_keur": comparison.scenario.total_cost,
        "scenario_cost_delta_keur": comparison.cost_delta,
        "scenario_cost_delta_pct": comparison.cost_delta_pct,
        "scenario_unit_cost_delta_eur_m3": comparison.unit_cost_delta,
        "cost_without_kainuu_keur": as_float(sweep["total_cost"].max()),
        "kainuu_route_capacity_slack": case.available[KAINUU]
        - case.capacity[KAINUU, "Mill North"],
        "softwood_cost_per_point_eur_m3": softwood_cost_per_point(base),
        "max_feasible_softwood_floor": {
            m: max_feasible_floor(case, m) for m in case.mill_names
        },
        "binding_constraints": binding_constraints(base).to_dicts(),
        "alternative_optima": {f"{s} -> {m}": list(v) for (s, m), v in ties.items()},
        "feasibility_headroom": headroom,
    }
    (OUTDIR / "headline_metrics.json").write_text(json.dumps(headline, indent=2))
    print(f"Wrote {len(list(OUTDIR.iterdir()))} files to {OUTDIR}")


if __name__ == "__main__":
    main()
