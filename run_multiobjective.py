"""Three-objective extension: generate and verify a Pareto front representation.

    uv run python run_multiobjective.py [n_points]

Writes to outputs/moo/. Independent of run_analysis.py -- it only reuses the
single-objective solver to locate the incumbent plan on the front.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import polars as pl

from upm_assignment.data import load_case
from upm_assignment.model import solve
from upm_assignment.moo_interactive import (
    write_parallel_coordinates,
    write_scatter_3d,
)
from upm_assignment.moo_report import (
    figure_parallel_coordinates,
    figure_projections,
    figure_tradeoff,
    format_bounds,
)
from upm_assignment.multiobjective import (
    CONCENTRATION,
    COST,
    OBJECTIVES,
    TRANSPORT,
    build_problem,
    describe_allocation,
    evaluate_allocation,
    knee_point,
    lexicographic_min_transport,
    optimise_single,
    payoff_table,
    represent,
    summarise,
)
from upm_assignment.report import apply_style

OUTDIR = Path(__file__).parent / "outputs" / "moo"
DEFAULT_POINTS = 60


def main(n_points: int = DEFAULT_POINTS) -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    apply_style()

    case = load_case()
    problem = build_problem(case)
    print(
        f"DESDEO problem: {len(problem.variables)} variable blocks, "
        f"{len(problem.objectives)} objectives, {len(problem.constraints)} constraints"
    )

    ideal, nadir, table = payoff_table(case, problem)
    table.write_csv(OUTDIR / "payoff_table.csv")
    print("ideal:", {k: round(v, 4) for k, v in ideal.items()})
    print("nadir (estimated):", {k: round(v, 4) for k, v in nadir.items()})

    # The incumbent is the cost-optimal plan itself, not a corner
    # recovered from the payoff table -- the cost-optimal solution is not unique,
    # so its transport and concentration depend on how the solver breaks ties.
    incumbent_solution = solve(case)
    incumbent = evaluate_allocation(case, incumbent_solution.allocation)
    print("incumbent:", {k: round(v, 4) for k, v in incumbent.items()})

    # The cost optimum is not unique. Tie-breaking on transport costs nothing and
    # is the clearest single result the three-objective view produces.
    _, improved = lexicographic_min_transport(case, problem)
    saving = incumbent[TRANSPORT] - improved[TRANSPORT]
    print(
        f"tie-broken for transport: {improved[TRANSPORT]:.2f} vs {incumbent[TRANSPORT]:.2f} "
        f"(-{saving:.2f} k€, -{100 * saving / incumbent[TRANSPORT]:.2f}%) at identical cost"
    )

    def progress(i: int, objs: dict[str, float]) -> None:
        if (i + 1) % 10 == 0 or i == 0:
            print(
                f"  IPR {i + 1}/{n_points}  cost={objs[COST]:.1f} conc={objs[CONCENTRATION]:.4f}"
            )

    representation = represent(
        case, problem, ideal, nadir, n_points=n_points, progress=progress
    )
    representation, dropped = representation.filter_nondominated()
    if dropped:
        print(
            f"filtered out {dropped} dominated solution(s) (weakly optimal at solver precision)"
        )
    front = summarise(case, representation)
    front.write_csv(OUTDIR / "pareto_representation.csv")
    format_bounds(ideal, nadir, incumbent, improved).write_csv(OUTDIR / "bounds.csv")

    print(
        f"{len(front)} solutions, all mutually non-dominated, all feasibility-checked"
    )

    cheapest_diverse = front.sort(CONCENTRATION).head(1).to_dicts()[0]
    knee = knee_point(front)
    print(
        f"knee: {knee[CONCENTRATION] * 100:.2f}% concentration at "
        f"{knee[COST] / 1000:.3f}M "
        f"(+{knee[COST] - incumbent[COST]:.0f} k€, "
        f"+{100 * (knee[COST] - incumbent[COST]) / incumbent[COST]:.2f}%)"
    )

    figure_tradeoff(
        front,
        incumbent,
        OUTDIR / "fig_cost_vs_concentration.png",
        y_symbol=COST,
        knee=knee,
        improved=improved,
    )
    figure_tradeoff(
        front,
        incumbent,
        OUTDIR / "fig_transport_vs_concentration.png",
        y_symbol=TRANSPORT,
        knee=knee,
        improved=improved,
    )
    figure_projections(front, incumbent, improved, OUTDIR / "fig_projections.png")
    figure_parallel_coordinates(
        front,
        incumbent,
        improved,
        ideal,
        nadir,
        OUTDIR / "fig_parallel_coordinates.png",
    )
    # The interactive views carry the full plan behind each point, so they take
    # described allocations rather than bare objective vectors.
    # Plan A is the untouched single-objective answer, which is the point: it is
    # dominated, and cost-only optimisation has no way to see that.
    least_cost_row = describe_allocation(case, incumbent_solution.allocation)
    lowest_co2_row = describe_allocation(
        case, optimise_single(case, problem, TRANSPORT)
    )
    write_scatter_3d(
        front,
        least_cost_row,
        OUTDIR / "pareto_3d.html",
        lowest_co2=lowest_co2_row,
        balanced=knee,
    )
    write_parallel_coordinates(
        front,
        OUTDIR / "pareto_parallel.html",
        least_cost=least_cost_row,
        lowest_co2=lowest_co2_row,
        balanced=knee,
    )

    headline = {
        "n_solutions": len(front),
        "dominated_filtered_out": dropped,
        "ideal": ideal,
        "nadir_estimated": nadir,
        "incumbent": incumbent,
        "front_ranges": {
            s: {"min": float(front[s].min()), "max": float(front[s].max())}  # type: ignore[arg-type]
            for s in OBJECTIVES
        },
        "full_diversification": {
            "concentration": cheapest_diverse[CONCENTRATION],
            "cost": cheapest_diverse[COST],
            "cost_premium_keur": cheapest_diverse[COST] - incumbent[COST],
            "cost_premium_pct": 100.0
            * (cheapest_diverse[COST] - incumbent[COST])
            / incumbent[COST],
        },
        "knee": {
            "concentration": knee[CONCENTRATION],
            "cost": knee[COST],
            "transport": knee[TRANSPORT],
            "premium_keur": knee[COST] - incumbent[COST],
            "premium_pct": 100.0 * (knee[COST] - incumbent[COST]) / incumbent[COST],
            "largest_source": knee["largest_source"],
        },
        "free_transport_saving": {
            "incumbent_transport": incumbent[TRANSPORT],
            "tie_broken_transport": improved[TRANSPORT],
            "saving_keur": saving,
            "saving_pct": 100.0 * saving / incumbent[TRANSPORT],
        },
    }
    (OUTDIR / "moo_headline.json").write_text(json.dumps(headline, indent=2))

    pl.Config.set_tbl_width_chars(140)
    print(
        front.select([COST, TRANSPORT, CONCENTRATION, "regions_used", "largest_source"])
        .sort(CONCENTRATION)
        .head(5)
    )
    print(f"Wrote {len(list(OUTDIR.iterdir()))} files to {OUTDIR}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_POINTS)
