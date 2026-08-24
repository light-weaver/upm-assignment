"""Figures and output tables for the management summary.

Colours come from a validated categorical palette (checked for colour-vision
deficiency separation and contrast against the light chart surface). Slots are
assigned by entity in a fixed order and never cycled; magnitude is shown with a
single-hue sequential ramp rather than a rainbow.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import polars as pl
import scienceplots  # noqa: F401  (registers the 'science' style with matplotlib)
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle

from upm_assignment.data import as_float
from upm_assignment.model import Solution
from upm_assignment.scenarios import (
    ScenarioComparison,
    allocation_matrix,
    binding_constraints,
)

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_MUTED = "#52514e"
SERIES = ("#2a78d6", "#eb6834", "#1baf7a")  # blue, orange, aqua
GRID = "#d9d8d4"

# Set by slide_style(); suppresses in-figure titles that would duplicate a slide heading.
SLIDE_MODE = False

# Single hue, light to dark: magnitude reads as depth, not as a change of colour.
VOLUME_CMAP = LinearSegmentedColormap.from_list(
    "volume", ["#eef4fc", "#9cc1ec", "#2a78d6", "#14406f"]
)


def apply_style() -> None:
    """Base styling: scienceplots for typography, overridden for the palette."""
    plt.style.use(["science", "no-latex"])
    mpl.rcParams.update(
        {
            "figure.facecolor": SURFACE,
            "axes.facecolor": SURFACE,
            "savefig.facecolor": SURFACE,
            "savefig.dpi": 200,
            "savefig.bbox": "tight",
            "text.color": INK,
            "axes.labelcolor": INK,
            "axes.edgecolor": GRID,
            "xtick.color": INK_MUTED,
            "ytick.color": INK_MUTED,
            "grid.color": GRID,
            "grid.linewidth": 0.5,
            "axes.grid": False,
            "font.size": 8,
            "axes.titlesize": 9,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "legend.frameon": False,
        }
    )


def slide_style() -> None:
    """Styling for figures that go on slides rather than into a document.

    Two differences from :func:`apply_style`. Type is larger, because a chart sized
    for a dense A4 page is set far too small once it is projected. And in-figure
    titles are suppressed -- on a slide the heading above the chart already says
    what it is, so keeping the baked-in title would print it twice.
    """
    global SLIDE_MODE
    apply_style()
    SLIDE_MODE = True
    mpl.rcParams.update(
        {
            "font.size": 11,
            "axes.titlesize": 12,
            "axes.labelsize": 11,
            "xtick.labelsize": 10,
            "ytick.labelsize": 10,
            "legend.fontsize": 10,
        }
    )


def document_style() -> None:
    """Restore document styling after :func:`slide_style`."""
    global SLIDE_MODE
    SLIDE_MODE = False
    apply_style()


def _fs(size: float) -> float:
    """Scale an explicitly-set font size for the current output medium.

    Most type follows rcParams, but annotations and in-axes labels are sized
    explicitly and would otherwise stay at document size on a slide.
    """
    return size * (1.45 if SLIDE_MODE else 1.0)


def _title(ax: plt.Axes, title: str, subtitle: str) -> None:
    """Draw the in-figure title, unless the figure is bound for a slide.

    Every figure in this package and in :mod:`upm_assignment.moo_report` routes
    its title through here, so this one guard covers nearly all of them.
    """
    if SLIDE_MODE:
        return
    ax.set_title(title, pad=14)
    ax.text(
        0.0,
        1.02,
        subtitle,
        transform=ax.transAxes,
        fontsize=_fs(7),
        color=INK_MUTED,
        va="bottom",
    )


def figure_allocation(solution: Solution, path: Path) -> Path:
    """The cost-minimising plan as a source x mill grid.

    Cell shade encodes volume; a ring marks a route running at its capacity limit,
    so the constraint story and the plan are legible in one object.
    """
    case = solution.case
    sources, mills = case.source_names, case.mill_names
    grid = np.array(
        [[solution.allocation[s, m] for m in mills] for s in sources], dtype=float
    )

    fig, ax = plt.subplots(figsize=(5.4, 4.0))
    vmax = grid.max()
    ax.imshow(grid, cmap=VOLUME_CMAP, vmin=0, vmax=vmax, aspect="auto")

    for i, s in enumerate(sources):
        for j, m in enumerate(mills):
            volume = grid[i, j]
            at_cap = volume > case.capacity[s, m] - 1e-6 and volume > 1e-6
            if volume > 1e-6:
                # Label ink flips on dark cells so text never relies on the fill.
                ax.text(
                    j,
                    i,
                    f"{volume:,.0f}",
                    ha="center",
                    va="center",
                    fontsize=_fs(7.5),
                    color="#ffffff" if volume > 0.55 * vmax else INK,
                    fontweight="bold" if at_cap else "normal",
                )
            if at_cap:
                ax.add_patch(
                    Rectangle(
                        (j - 0.5, i - 0.5),
                        1,
                        1,
                        fill=False,
                        edgecolor=SERIES[1],
                        linewidth=1.8,
                        zorder=3,
                    )
                )

    ax.set_xticks(range(len(mills)), mills)
    ax.set_yticks(range(len(sources)), sources)
    ax.set_xticks(np.arange(-0.5, len(mills)), minor=True)
    ax.set_yticks(np.arange(-0.5, len(sources)), minor=True)
    # A 2px surface gap between cells, rather than borderless blocks.
    ax.grid(which="minor", color=SURFACE, linewidth=2)
    ax.tick_params(which="minor", length=0)
    ax.tick_params(which="major", length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)

    _title(
        ax,
        "Cost-minimising allocation",
        "1,000 m³ per source–mill route · orange outline = route at capacity",
    )
    fig.savefig(path)
    plt.close(fig)
    return path


def figure_kainuu_sweep(
    sweep: pl.DataFrame, base_available: float, scenario_available: float, path: Path
) -> Path:
    """Total cost against Kainuu availability, with the two decision points marked."""
    x = sweep["available"].to_numpy()
    y = sweep["total_cost"].to_numpy() / 1000.0  # EUR million

    fig, ax = plt.subplots(figsize=(5.4, 3.2))
    ax.plot(x, y, color=SERIES[0], linewidth=2, solid_capstyle="round", zorder=3)

    base_cost = float(np.interp(base_available, x, y))
    scen_cost = float(np.interp(scenario_available, x, y))
    for xv, yv, label, colour, align, dx in (
        (base_available, base_cost, "Base 220", SERIES[0], "right", -10),
        (scenario_available, scen_cost, "−30% · 154", SERIES[1], "left", 10),
    ):
        ax.plot([xv], [yv], "o", ms=7, color=colour, mec=SURFACE, mew=2, zorder=4)
        ax.annotate(
            f"{label}\n€{yv:.2f}M",
            (xv, yv),
            textcoords="offset points",
            xytext=(dx, 8),
            ha=align,
            fontsize=_fs(7),
            color=INK_MUTED,
        )

    ax.set_xlabel("Kainuu availability (1,000 m³)")
    ax.set_ylabel("Total delivered cost (€M)")
    ax.grid(axis="y", alpha=0.7)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(top=False, right=False, which="both")
    ax.set_ylim(min(y) - 0.10, max(y) + 0.20)
    ax.set_xlim(-8, base_available + 8)

    # The y-axis is deliberately not zero-based -- the point is the shape of the
    # sensitivity -- so the subtitle states the true magnitude of the spread.
    spread = 100.0 * (max(y) - min(y)) / min(y)
    _title(
        ax,
        "Cost exposure to Kainuu availability",
        f"Flat above 210: route capacity, not forest, is the limit · "
        f"full range spans only {spread:.1f}% of total cost",
    )
    fig.savefig(path)
    plt.close(fig)
    return path


def figure_binding(solution: Solution, path: Path) -> Path:
    """What the tight constraints are worth at the margin, in €/m³."""
    frame = binding_constraints(solution).sort("marginal_value")
    kinds = ["Softwood floor", "Route capacity", "Region availability"]
    colour_of = dict(zip(kinds, SERIES, strict=False))

    labels = [
        f"{n} — min softwood" if k == "Softwood floor" else n
        for n, k in zip(frame["name"], frame["kind"], strict=True)
    ]
    values = frame["marginal_value"].to_numpy()
    colours = [colour_of.get(k, SERIES[0]) for k in frame["kind"]]

    fig, ax = plt.subplots(figsize=(5.4, 2.8))
    bars = ax.barh(labels, values, color=colours, height=0.62, zorder=3)
    for bar, value in zip(bars, values, strict=True):
        ax.text(
            bar.get_width() + max(values) * 0.02,
            bar.get_y() + bar.get_height() / 2,
            f"€{value:.2f}",
            va="center",
            fontsize=_fs(7.5),
            color=INK,
        )

    handles = [
        plt.Line2D([], [], marker="s", ls="", ms=6, color=colour_of[k])
        for k in kinds
        if k in set(frame["kind"])
    ]
    present = [k for k in kinds if k in set(frame["kind"])]
    ax.legend(handles, present, loc="lower right", fontsize=_fs(7), handletextpad=0.4)

    # Each constraint's right-hand side is a volume, but not the same volume:
    # capacity and availability are m3 of wood, the floor is m3 of softwood
    # content. The axis label says so rather than implying one common unit.
    ax.set_xlabel("€ saved per additional m³ of the limiting quantity")
    ax.set_xlim(0, max(values) * 1.22)
    ax.grid(axis="x", alpha=0.7)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.tick_params(top=False, right=False, which="both")
    ax.minorticks_off()

    _title(
        ax,
        "What is actually binding",
        "Route capacity and availability in m³ of wood; the floor in m³ of softwood content",
    )
    fig.savefig(path)
    plt.close(fig)
    return path


def figure_softwood_floors(
    sweeps: dict[str, pl.DataFrame],
    base_cost: float,
    base_floors: dict[str, float],
    path: Path,
) -> Path:
    """Small multiples: the cost of each mill's quality specification.

    One panel per mill because it is the same measure across three entities; a
    single panel with three lines would invite comparison of levels that are not
    comparable, since each mill starts from a different floor.
    """
    fig, axes = plt.subplots(1, len(sweeps), figsize=(6.6, 2.6), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, (mill, frame) in zip(axes, sweeps.items(), strict=True):
        feasible = frame.filter(pl.col("feasible"))
        x = feasible["floor"].to_numpy() * 100
        y = (feasible["total_cost"].to_numpy() - base_cost) / 1000.0
        left, right = (
            as_float(frame["floor"].min()) * 100,
            as_float(frame["floor"].max()) * 100,
        )

        ax.set_xlim(left, right)
        infeasible = frame.filter(~pl.col("feasible"))
        if infeasible.height:
            edge = as_float(infeasible["floor"].min()) * 100
            ax.axvspan(edge, right, color=SERIES[1], alpha=0.13, lw=0, zorder=0)
            # A band pinned to the right edge has no room for an inside label;
            # right-align it against the edge instead of letting it overflow.
            wide = (right - edge) > (right - left) * 0.08
            ax.text(
                edge + (right - left) * (0.02 if wide else -0.02),
                0.95,
                "infeasible",
                transform=ax.get_xaxis_transform(),
                fontsize=_fs(6.5),
                color=SERIES[1],
                va="top",
                ha="left" if wide else "right",
            )

        ax.axhline(0, color=GRID, linewidth=0.8, zorder=1)
        ax.plot(x, y, color=SERIES[0], linewidth=2, solid_capstyle="round", zorder=3)

        # The floor the business actually specifies today, for orientation.
        current = as_float(base_floors[mill]) * 100
        ax.axvline(current, color=INK_MUTED, linewidth=0.8, ls=(0, (3, 2)), zorder=2)
        ax.text(
            current,
            0.62,
            f" today {current:.0f}%",
            transform=ax.get_xaxis_transform(),
            fontsize=_fs(6.5),
            color=INK_MUTED,
            va="bottom",
        )

        ax.set_title(mill, fontsize=_fs(8), loc="left")
        ax.set_xlabel("Minimum softwood share (%)")
        ax.grid(axis="y", alpha=0.7)
        ax.set_axisbelow(True)
        ax.minorticks_off()
        ax.tick_params(top=False, right=False)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)

    axes[0].set_ylabel("Cost vs base (€M)")
    if not SLIDE_MODE:
        fig.suptitle(
            "What each quality specification costs",
            x=0.0,
            y=1.10,
            ha="left",
            fontsize=_fs(9),
            fontweight="bold",
        )
        fig.text(
            0.0,
            1.03,
            "Flat = the floor is free, the cheapest plan already clears it. "
            "Only Mill Central's floor costs money today.",
            fontsize=_fs(7),
            color=INK_MUTED,
        )
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def write_tables(base: Solution, comparison: ScenarioComparison, outdir: Path) -> None:
    """Persist every number quoted in the summary as a CSV."""
    allocation_matrix(base).write_csv(outdir / "allocation_base.csv")
    allocation_matrix(comparison.scenario).write_csv(
        outdir / "allocation_kainuu_downside.csv"
    )
    binding_constraints(base).write_csv(outdir / "binding_constraints_base.csv")
    binding_constraints(comparison.scenario).write_csv(
        outdir / "binding_constraints_kainuu_downside.csv"
    )
    comparison.reallocation().write_csv(outdir / "reallocation_kainuu_downside.csv")
