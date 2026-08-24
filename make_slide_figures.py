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
    CONCENTRATION,
    COST,
    TRANSPORT,
    build_problem,
    describe_allocation,
    evaluate_allocation,
    knee_point,
    lexicographic_min_transport,
    optimise_single,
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


def _supply_slide(title: str, subtitle: str, case, plan: dict) -> str:
    """One backup slide holding a plan's full source-to-mill allocation."""
    mills = case.mill_names
    header = " | ".join(["Source", *mills, "Used / Available"])
    rule = "|:--|" + "--:|" * (len(mills) + 1)
    # These slides are a full eight-row table plus a caption, which does not fit
    # at the deck's base size.
    lines = [
        f"## {title}",
        "",
        "\\small",
        "",
        subtitle,
        "",
        f"| {header} |",
        rule,
    ]
    for source in case.source_names:
        cells = []
        used = 0.0
        for mill in mills:
            volume = float(plan.get(f"x|{source}|{mill}", 0.0) or 0.0)
            used += volume
            at_cap = volume > case.capacity[source, mill] - 1e-6 and volume > 1e-6
            if volume <= 1e-6:
                cells.append("—")
            else:
                cells.append(f"**{volume:,.0f}**" if at_cap else f"{volume:,.0f}")
        lines.append(
            f"| {source} | "
            + " | ".join(cells)
            + f" | {used:,.0f} / {case.available[source]:,.0f} |"
        )
    lines.append("")
    return "\n".join(lines)


def write_supply_backup(case, representation, problem, incumbent: dict) -> Path:
    """Backup slides with the full allocation behind the two alternative plans.

    Generated rather than written into the deck by hand: the knee is read off a
    stochastic sample of the front and moves a little between runs, so a
    hand-copied table would drift out of step with the analysis.
    """
    knee = knee_point(representation)
    co2 = describe_allocation(case, optimise_single(case, problem, TRANSPORT))

    def head(plan: dict) -> str:
        return (
            f"Cost **€{plan[COST] / 1000:.3f}M** "
            f"transport **€{plan[TRANSPORT] / 1000:.3f}M** "
            f"({plan[TRANSPORT] - incumbent[TRANSPORT]:+,.0f}k) · "
            f"largest single source **{plan[CONCENTRATION] * 100:.1f}%**"
        )

    text = "\n\n".join(
        [
            _supply_slide(
                "A7 · Supply detail: lowest-CO₂ plan",
                head(co2)
                + "\n\nTransport-minimal plan. Bold marks a route at its capacity"
                " limit; volumes in 1,000 m³.",
                case,
                co2,
            ),
            _supply_slide(
                "A8 · Supply detail: knee plan",
                head(knee) + "\n\nKnee of the cost-against-diversification curve,  on"
                " slide 5. Six regions sit level at the minimax cap.",
                case,
                knee,
            ),
        ]
    )
    path = OUTDIR / "supply_backup.md"
    path.write_text(text + "\n", encoding="utf8")
    return path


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

    write_supply_backup(case, representation, problem, incumbent)
    print(f"Wrote {len(list(OUTDIR.iterdir()))} slide assets to {OUTDIR}")


if __name__ == "__main__":
    main()
