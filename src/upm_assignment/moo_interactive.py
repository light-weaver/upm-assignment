"""Interactive views of the Pareto front (Plotly), as companions to the static figures.

Two separate pages, because they answer different questions and each wants the
whole window:

* ``pareto_3d.html`` is a rotatable scatter of the three objectives. Hovering a
  point shows its objective values *and the full source-to-mill supply table*, so
  a solution can be read off the chart without going back to the CSV.
* ``pareto_parallel.html`` is brushable parallel coordinates. Dragging a range on
  any axis filters the set, which is how a decision maker narrows a
  representation to a shortlist without committing to weights first.

Plotly ships with DESDEO, so this adds no dependency.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import plotly.graph_objects as go
import polars as pl

from upm_assignment.multiobjective import CONCENTRATION, COST, TRANSPORT
from upm_assignment.report import INK, INK_MUTED, SERIES, SURFACE

FRONT, INCUMBENT, IMPROVED = SERIES[0], SERIES[1], SERIES[2]
KNEE = "#14406f"  # darkest step of the volume ramp, so it reads as an anchor
# The front is drawn in a light tint on the parallel-coordinates page so the
# three named plans read on top of sixty background lines.
FRONT_TINT = "#9cc1ec"
ROUTE_PREFIX = "x|"
# Plotly renders hover text as SVG, which collapses ordinary runs of spaces;
# non-breaking spaces are what actually hold a column aligned.
NBSP = " "


def _supply_table(row: dict, threshold: float = 1e-6) -> str:
    """Render one solution's allocation as an aligned table for the hover box.

    Only routes carrying volume are listed. A full eight-by-three grid of mostly
    zeros would not fit in a hover label and would bury the few numbers that
    matter.
    """
    shipments: dict[str, dict[str, float]] = {}
    for key, volume in row.items():
        if not key.startswith(ROUTE_PREFIX) or volume is None or volume <= threshold:
            continue
        _, source, mill = key.split("|")
        shipments.setdefault(source, {})[mill] = float(volume)

    if not shipments:
        return ""

    width = max(len(s) for s in shipments)
    lines = ["<b>Supply plan (1,000 m³)</b>"]
    for source in sorted(shipments, key=lambda s: -sum(shipments[s].values())):
        parts = [
            f"{mill.replace('Mill ', '')} {volume:,.0f}"
            for mill, volume in sorted(shipments[source].items())
        ]
        padded = source.ljust(width).replace(" ", NBSP)
        lines.append(f"{padded}{NBSP}{NBSP}{', '.join(parts)}")
    return "<br>".join(lines)


def _hover_rows(rows: list[dict], heading: str | None = None) -> list[str]:
    """Objective values plus the supply table, one string per plan."""
    return [
        "<br>".join(
            ([f"<b>{heading}</b>"] if heading else [])
            + [
                (
                    f"<b>Cost €{row[COST] / 1000:.3f}M</b>"
                    f"{NBSP}·{NBSP}Transport €{row[TRANSPORT] / 1000:.3f}M"
                ),
                (
                    f"Max single-source share {row[CONCENTRATION] * 100:.2f}%"
                    f"{NBSP}({row['largest_source']})"
                ),
                f"Regions used {row['regions_used']}",
                "",
                _supply_table(row),
            ]
        )
        for row in rows
    ]


def _hover_text(front: pl.DataFrame) -> list[str]:
    return _hover_rows(list(front.iter_rows(named=True)))


def _layout(title: str, subtitle: str) -> dict:
    return {
        "title": {
            "text": f"{title}<br><sup>{subtitle}</sup>",
            "x": 0.01,
            "xanchor": "left",
        },
        "paper_bgcolor": SURFACE,
        "plot_bgcolor": SURFACE,
        "font": {"color": INK, "size": 13},
        "legend": {"orientation": "h", "y": -0.06, "font": {"color": INK_MUTED}},
        # Monospace hover so the supply table's columns line up.
        "hoverlabel": {
            "font": {"family": "DejaVu Sans Mono, Consolas, monospace", "size": 12},
            "align": "left",
        },
    }


def _highlights(
    least_cost: dict, lowest_co2: dict | None, balanced: dict | None
) -> list[tuple[dict, str, str, str]]:
    """The three plans marked on top of the front, in legend order.

    Plan A is what cost-only optimisation returns; it sits off the front because
    it is dominated. B and C are what the extra objectives expose. Neither is put
    forward as the answer.
    """
    marks: list[tuple[dict, str, str, str]] = [
        (least_cost, "A · Cost minimisation (dominated)", INCUMBENT, "diamond")
    ]
    if lowest_co2 is not None:
        marks.append((lowest_co2, "B · Lowest CO₂", IMPROVED, "diamond-open"))
    if balanced is not None:
        marks.append((balanced, "C · Balanced", KNEE, "square"))
    return marks


def write_scatter_3d(
    front: pl.DataFrame,
    least_cost: dict,
    path: Path,
    lowest_co2: dict | None = None,
    balanced: dict | None = None,
) -> Path:
    """Rotatable 3-D scatter of the three objectives, with supply tables on hover.

    The front is drawn as a cloud and the three options are marked on top of it,
    each with its own supply table on hover, so a reader can compare the plans
    themselves rather than only their objective values.
    """
    fig = go.Figure()
    fig.add_trace(
        go.Scatter3d(
            x=front[CONCENTRATION].to_numpy() * 100,
            y=front[COST].to_numpy() / 1000,
            z=front[TRANSPORT].to_numpy() / 1000,
            mode="markers",
            marker={"size": 5, "color": FRONT, "opacity": 0.85},
            name="Pareto front",
            text=_hover_text(front),
            hoverinfo="text",
        )
    )
    for row, label, colour, symbol in _highlights(least_cost, lowest_co2, balanced):
        fig.add_trace(
            go.Scatter3d(
                x=[row[CONCENTRATION] * 100],
                y=[row[COST] / 1000],
                z=[row[TRANSPORT] / 1000],
                mode="markers",
                marker={"size": 9, "color": colour, "symbol": symbol},
                name=label,
                text=_hover_rows([row], heading=label),
                hoverinfo="text",
            )
        )

    fig.update_layout(
        **_layout(
            "Pareto front, three objectives",
            "Drag to rotate. Hover a point for its objective values and supply plan.",
        ),
        scene={
            "xaxis_title": "Max source share (%)",
            "yaxis_title": "Total cost (€M)",
            "zaxis_title": "Transport (€M)",
            "xaxis": {"backgroundcolor": SURFACE},
            "yaxis": {"backgroundcolor": SURFACE},
            "zaxis": {"backgroundcolor": SURFACE},
        },
        margin={"l": 0, "r": 0, "t": 80, "b": 40},
        height=720,
    )
    # Inline the library rather than pulling from a CDN: the page has to work
    # offline, from a zip, on a reviewer's machine.
    fig.write_html(path, include_plotlyjs=True, full_html=True)
    return path


def write_parallel_coordinates(
    front: pl.DataFrame,
    path: Path,
    least_cost: dict | None = None,
    lowest_co2: dict | None = None,
    balanced: dict | None = None,
) -> Path:
    """Brushable parallel coordinates over the representation.

    Plotly draws parallel coordinates as one trace, so a named plan cannot simply
    be overlaid on top. Instead the named plans are appended as extra lines and
    the whole set is coloured by role rather than by a continuous variable, with a
    labelled colour bar standing in for a legend.

    There is no per-line hover in this trace type, so the supply tables live on
    the 3-D page.
    """
    named = (
        [
            (row, label)
            for row, label, _, _ in _highlights(least_cost, lowest_co2, balanced)
            if row is not None
        ]
        if least_cost is not None
        else []
    )

    def column(symbol: str, scale: float = 1.0) -> np.ndarray:
        base = front[symbol].to_numpy() * scale
        return np.concatenate([base, [row[symbol] * scale for row, _ in named]])

    regions = np.concatenate(
        [
            front["regions_used"].to_numpy(),
            [row["regions_used"] for row, _ in named],
        ]
    )
    # 0 = the front itself, then one band per named plan.
    role = np.concatenate([np.zeros(front.height), np.arange(1, len(named) + 1)])
    palette = [FRONT_TINT, INCUMBENT, IMPROVED, KNEE][: len(named) + 1]
    bands = len(palette)
    colorscale = [
        [i / bands if j == 0 else (i + 1) / bands, colour]
        for i, colour in enumerate(palette)
        for j in (0, 1)
    ]

    fig = go.Figure(
        go.Parcoords(
            line={
                "color": role,
                "colorscale": colorscale,
                "cmin": 0,
                "cmax": bands,
                "showscale": True,
                "colorbar": {
                    "tickmode": "array",
                    "tickvals": [i + 0.5 for i in range(bands)],
                    "ticktext": ["Pareto front"] + [label for _, label in named],
                    "x": 1.02,
                    "thickness": 14,
                    "len": 0.6,
                },
            },
            dimensions=[
                {"label": "Total cost (€M)", "values": column(COST, 1 / 1000)},
                {"label": "Transport (€M)", "values": column(TRANSPORT, 1 / 1000)},
                {"label": "Max source share (%)", "values": column(CONCENTRATION, 100)},
                {"label": "Regions used", "values": regions},
            ],
        )
    )
    fig.update_layout(
        **_layout("Trade-offs across the representation", subtitle=""),
        margin={"l": 90, "r": 160, "t": 90, "b": 50},
        height=620,
    )
    fig.write_html(path, include_plotlyjs=True, full_html=True)
    return path
