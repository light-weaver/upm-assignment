"""Figures for the three-objective analysis.

Reuses the palette and styling from :mod:`upm_assignment.report` so these charts
sit beside the single-objective ones as one system. The cost-optimal plan (the
recommendation in SUMMARY.md) is drawn on every figure as the *incumbent*, so
each chart answers "where does today's plan sit on this front?" rather than
showing an anonymous point cloud.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import polars as pl

from upm_assignment import report
from upm_assignment.multiobjective import (
    CONCENTRATION,
    COST,
    OBJECTIVES,
    TRANSPORT,
)
from upm_assignment.report import GRID, INK, INK_MUTED, SERIES, SURFACE, _fs, _title

FRONT = SERIES[0]
INCUMBENT = SERIES[1]
IMPROVED = SERIES[2]

SHORT_LABELS = {
    COST: "Total cost (€M)",
    TRANSPORT: "Transport cost (€M)",
    CONCENTRATION: "Max single-source share",
}


def _scale(symbol: str, values: np.ndarray) -> np.ndarray:
    """Costs are reported in €M; the concentration share is left as a fraction."""
    return values / 1000.0 if symbol in (COST, TRANSPORT) else values


def figure_tradeoff(
    front: pl.DataFrame,
    incumbent: dict[str, float],
    path: Path,
    y_symbol: str = COST,
    knee: dict | None = None,
    improved: dict | None = None,
) -> Path:
    """Diversification against one other objective, with the decision points marked.

    ``y_symbol`` selects what diversification is being traded against. Cost is the
    right axis for the written report, where the question is what the plan costs.
    Transport is the right axis for the slide, because it is the CO2 proxy and it
    moves an order of magnitude more in relative terms: across the front cost
    varies by about 1.5% while transport varies by about 11%.

    The knee is marked because it is where the exchange rate turns. The tie-broken
    plan is marked, when supplied, because on the transport axis it shows the free
    saving as a straight drop at unchanged diversification.
    """
    x = front[CONCENTRATION].to_numpy() * 100
    y = front[y_symbol].to_numpy() / 1000.0
    label = "Total delivered cost (€M)" if y_symbol == COST else "Transport cost (€M)"

    order = np.argsort(x)
    fig, ax = plt.subplots(figsize=(5.4, 3.4))
    ax.plot(x[order], y[order], color=FRONT, linewidth=1.2, alpha=0.5, zorder=2)
    ax.plot(
        x,
        y,
        "o",
        ms=5,
        color=FRONT,
        mec=SURFACE,
        mew=1.0,
        zorder=3,
        label="Pareto front (IPR)",
    )

    ix, iy = incumbent[CONCENTRATION] * 100, incumbent[y_symbol] / 1000.0
    ax.plot(
        [ix],
        [iy],
        "D",
        ms=8,
        color=INCUMBENT,
        mec=SURFACE,
        mew=1.5,
        zorder=5,
        label="Incumbent plan",
    )

    if improved is not None and abs(improved[y_symbol] - incumbent[y_symbol]) > 1e-6:
        px, py = improved[CONCENTRATION] * 100, improved[y_symbol] / 1000.0
        ax.annotate(
            "",
            xy=(px, py),
            xytext=(ix, iy),
            arrowprops={"arrowstyle": "->", "color": IMPROVED, "lw": 1.6},
            zorder=4,
        )
        ax.plot(
            [px],
            [py],
            "*",
            ms=13,
            color=IMPROVED,
            mec=SURFACE,
            mew=1.0,
            zorder=7,
            label="Same cost, tie-broken",
        )
        ax.annotate(
            f"free: −€{incumbent[y_symbol] - improved[y_symbol]:.0f}k",
            (px, py),
            textcoords="offset points",
            xytext=(-5, 12),
            ha="right",
            va="center",
            fontsize=_fs(7),
            color=IMPROVED,
        )

    if knee is not None:
        kx, ky = knee[CONCENTRATION] * 100, knee[y_symbol] / 1000.0
        ax.plot(
            [kx],
            [ky],
            "s",
            ms=8,
            color=INK,
            mec=SURFACE,
            mew=1.5,
            zorder=6,
            label="Knee: best exchange rate",
        )
        ax.annotate(
            f"knee at {kx:.1f}%",
            (kx, ky),
            textcoords="offset points",
            xytext=(6, 12),
            ha="left",
            fontsize=_fs(7),
            color=INK_MUTED,
        )

    ax.set_xlabel("Largest share taken from any one region (%)")
    ax.set_ylabel(label)
    ax.grid(axis="y", alpha=0.7)
    ax.set_axisbelow(True)
    ax.minorticks_off()
    ax.tick_params(top=False, right=False, which="both")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.legend(loc="upper right", fontsize=_fs(6.5))

    _title(
        ax,
        "What diversification costs",
        "Every point is a cost-minimal plan for its level of supply concentration",
    )
    fig.savefig(path)
    plt.close(fig)
    return path


def figure_projections(
    front: pl.DataFrame,
    incumbent: dict[str, float],
    improved: dict[str, float],
    path: Path,
) -> Path:
    """All three pairwise projections, to show the shape of the front honestly.

    With three objectives the temptation is a 3-D scatter, which is hard to read
    off a page. Three flat projections show the same information and make it
    obvious if the front is really only two-dimensional.
    """
    pairs = [(CONCENTRATION, COST), (CONCENTRATION, TRANSPORT), (COST, TRANSPORT)]
    fig, axes = plt.subplots(1, 3, figsize=(6.8, 2.5))

    for ax, (sx, sy) in zip(np.atleast_1d(axes), pairs, strict=True):
        x = _scale(sx, front[sx].to_numpy())
        y = _scale(sy, front[sy].to_numpy())
        if sx == CONCENTRATION:
            x = x * 100
        ax.plot(x, y, "o", ms=4, color=FRONT, mec=SURFACE, mew=0.8, zorder=3)

        ix = _scale(sx, np.array([incumbent[sx]]))[0] * (
            100 if sx == CONCENTRATION else 1
        )
        iy = _scale(sy, np.array([incumbent[sy]]))[0]
        ax.plot([ix], [iy], "D", ms=7, color=INCUMBENT, mec=SURFACE, mew=1.2, zorder=5)

        px = _scale(sx, np.array([improved[sx]]))[0] * (
            100 if sx == CONCENTRATION else 1
        )
        py = _scale(sy, np.array([improved[sy]]))[0]
        ax.plot([px], [py], "*", ms=11, color=IMPROVED, mec=SURFACE, mew=0.8, zorder=6)
        if (px, py) != (ix, iy):
            ax.annotate(
                "",
                xy=(px, py),
                xytext=(ix, iy),
                arrowprops={"arrowstyle": "->", "color": IMPROVED, "lw": 1.1},
                zorder=4,
            )

        ax.set_xlabel(
            "Max single-source share (%)" if sx == CONCENTRATION else SHORT_LABELS[sx],
            fontsize=_fs(7),
        )
        ax.set_ylabel(SHORT_LABELS[sy], fontsize=_fs(7))
        ax.grid(alpha=0.6)
        ax.set_axisbelow(True)
        ax.minorticks_off()
        ax.tick_params(top=False, right=False, labelsize=_fs(7))
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)

    # These bypass _title(), so the slide guard is applied directly here.
    if not report.SLIDE_MODE:
        fig.suptitle(
            "The front from every angle",
            x=0.0,
            y=1.10,
            ha="left",
            fontsize=_fs(9),
            fontweight="bold",
        )
        fig.text(
            0.0,
            1.02,
            "Diamond = plan recommended in SUMMARY.md; star = same plan tie-broken "
            "for transport. The move is free, and cost/transport are near-collinear.",
            fontsize=_fs(7),
            color=INK_MUTED,
        )
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def figure_parallel_coordinates(
    front: pl.DataFrame,
    incumbent: dict[str, float],
    improved: dict[str, float],
    ideal: dict[str, float],
    nadir: dict[str, float],
    path: Path,
) -> Path:
    """Parallel coordinates over the representation, incumbent emphasised.

    Each objective is normalised to its own [ideal, nadir] range, so 0 is the
    best achievable on that axis and 1 the worst on this front. A line that
    slopes down from left to right is trading cost away for diversification.
    """
    fig, ax = plt.subplots(figsize=(5.6, 3.2))
    axis_x = np.arange(len(OBJECTIVES))

    def normalise(values: dict[str, float]) -> np.ndarray:
        return np.array(
            [
                (values[s] - ideal[s]) / (nadir[s] - ideal[s])
                if nadir[s] > ideal[s]
                else 0.0
                for s in OBJECTIVES
            ]
        )

    for row in front.select(list(OBJECTIVES)).iter_rows(named=True):
        ax.plot(
            axis_x,
            normalise(row),
            color=FRONT,
            alpha=0.30,
            linewidth=1.0,
            zorder=2,
        )
    # One labelled line so the legend is not describing an unlabelled bundle.
    ax.plot([], [], color=FRONT, alpha=0.6, linewidth=1.0, label="Pareto front (IPR)")
    ax.plot(
        axis_x,
        normalise(incumbent),
        color=INCUMBENT,
        linewidth=2.6,
        zorder=5,
        marker="D",
        ms=6,
        mec=SURFACE,
        mew=1.2,
        label="Incumbent (SUMMARY.md plan)",
    )
    ax.plot(
        axis_x,
        normalise(improved),
        color=IMPROVED,
        linewidth=2.2,
        zorder=6,
        marker="*",
        ms=10,
        mec=SURFACE,
        mew=0.8,
        linestyle=(0, (4, 2)),
        label="Same cost, tie-broken for transport",
    )

    for tick in axis_x:
        ax.axvline(float(tick), color=GRID, linewidth=0.8, zorder=1)
    ax.set_xticks(axis_x, [SHORT_LABELS[s] for s in OBJECTIVES], fontsize=_fs(7.5))
    ax.set_ylabel("Normalised: 0 = best on this front, 1 = worst")
    ax.set_ylim(-0.06, 1.06)
    ax.set_xlim(-0.15, len(OBJECTIVES) - 0.85)
    ax.minorticks_off()
    ax.tick_params(top=False, right=False, which="both", length=0)
    for side in ("top", "right", "bottom"):
        ax.spines[side].set_visible(False)
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.06),
        ncol=3,
        fontsize=_fs(6.5),
        columnspacing=1.2,
        handlelength=1.8,
    )

    _title(
        ax,
        "Trade-offs across the representation",
        "The incumbent is one corner of the front — and its transport is free to improve",
    )
    fig.savefig(path)
    plt.close(fig)
    return path


def format_bounds(
    ideal: dict[str, float],
    nadir: dict[str, float],
    incumbent: dict[str, float],
    improved: dict[str, float],
) -> pl.DataFrame:
    """Ideal / nadir / incumbent side by side, for the report."""
    return pl.DataFrame(
        [
            {
                "objective": SHORT_LABELS[s],
                "ideal": ideal[s],
                "nadir_estimated": nadir[s],
                "incumbent": incumbent[s],
                "incumbent_tie_broken": improved[s],
            }
            for s in OBJECTIVES
        ]
    )
