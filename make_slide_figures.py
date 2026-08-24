"""Regenerate the figures at slide proportions into outputs/slides/.

    uv run python make_slide_figures.py

Same figure functions as the written report -- only the styling differs: larger
type, and the in-figure titles suppressed because the slide heading already says
what each chart is. Run run_analysis.py and run_multiobjective.py first; this
reads their solved results rather than re-solving anything expensive.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

from upm_assignment.data import KAINUU, load_case
from upm_assignment.model import solve
from upm_assignment.moo_report import (
    figure_parallel_coordinates,
    figure_projections,
    figure_tradeoff,
)
from upm_assignment.multiobjective import (
    TRANSPORT,
    build_problem,
    evaluate_allocation,
    knee_point,
    lexicographic_min_transport,
    payoff_table,
)
from upm_assignment.report import (
    document_style,
    figure_allocation,
    figure_binding,
    figure_kainuu_sweep,
    figure_softwood_floors,
    slide_style,
)
from upm_assignment.scenarios import (
    KAINUU_DOWNSIDE,
    availability_sweep,
    softwood_floor_sweep,
)

OUTDIR = Path(__file__).parent / "outputs" / "slides"
MOO_DIR = Path(__file__).parent / "outputs" / "moo"
FLOOR_RANGES = {
    "Mill North": (0.60, 0.80),
    "Mill Central": (0.50, 0.75),
    "Mill South": (0.40, 0.65),
}


def main() -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    front = MOO_DIR / "pareto_representation.csv"
    if not front.exists():
        raise SystemExit(
            "outputs/moo/pareto_representation.csv missing — "
            "run `uv run python run_multiobjective.py` first"
        )

    slide_style()
    try:
        case = load_case()
        base = solve(case)

        figure_allocation(base, OUTDIR / "fig_allocation.png")
        figure_binding(base, OUTDIR / "fig_binding.png")

        sweep = availability_sweep(case, KAINUU, steps=44)
        figure_kainuu_sweep(
            sweep,
            case.available[KAINUU],
            case.available[KAINUU] * KAINUU_DOWNSIDE,
            OUTDIR / "fig_kainuu_sweep.png",
        )

        floor_sweeps = {
            mill: softwood_floor_sweep(case, mill, lo, hi, steps=20)
            for mill, (lo, hi) in FLOOR_RANGES.items()
        }
        figure_softwood_floors(
            floor_sweeps,
            base.total_cost,
            case.min_softwood,
            OUTDIR / "fig_softwood_floors.png",
        )

        # The Pareto front is read back rather than regenerated: IPR is stochastic,
        # so re-running it would put different points on the slides than in the
        # written report.
        representation = pl.read_csv(front)
        incumbent = evaluate_allocation(case, base.allocation)
        problem = build_problem(case)
        ideal, nadir, _ = payoff_table(case, problem)
        _, improved = lexicographic_min_transport(case, problem)

        # The slide trades diversification against transport rather than cost:
        # transport is the CO2 proxy and moves far more in relative terms.
        figure_tradeoff(
            representation,
            incumbent,
            OUTDIR / "fig_transport_vs_concentration.png",
            y_symbol=TRANSPORT,
            knee=knee_point(representation),
            improved=improved,
        )
        figure_projections(
            representation, incumbent, improved, OUTDIR / "fig_projections.png"
        )
        figure_parallel_coordinates(
            representation,
            incumbent,
            improved,
            ideal,
            nadir,
            OUTDIR / "fig_parallel_coordinates.png",
        )
    finally:
        # Leave global styling as it was, so a later import does not inherit it.
        document_style()

    print(f"Wrote {len(list(OUTDIR.iterdir()))} slide figures to {OUTDIR}")


if __name__ == "__main__":
    main()
