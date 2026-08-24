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

import plotly.graph_objects as go
import polars as pl

from upm_assignment.multiobjective import CONCENTRATION, COST, TRANSPORT
from upm_assignment.report import INK, INK_MUTED, SERIES, SURFACE

FRONT, INCUMBENT = SERIES[0], SERIES[1]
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


def _hover_text(front: pl.DataFrame) -> list[str]:
    """Objective values plus the supply table, one string per solution."""
    return [
        "<br>".join(
            [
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
        for row in front.iter_rows(named=True)
    ]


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


def write_scatter_3d(
    front: pl.DataFrame, incumbent: dict[str, float], path: Path
) -> Path:
    """Rotatable 3-D scatter of the three objectives, with supply tables on hover."""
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
    fig.add_trace(
        go.Scatter3d(
            x=[incumbent[CONCENTRATION] * 100],
            y=[incumbent[COST] / 1000],
            z=[incumbent[TRANSPORT] / 1000],
            mode="markers",
            marker={"size": 10, "color": INCUMBENT, "symbol": "diamond"},
            name="Incumbent (cost-optimal)",
            hoverinfo="text",
            text=["Incumbent: the cost-optimal plan in the recommendation"],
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


def write_parallel_coordinates(front: pl.DataFrame, path: Path) -> Path:
    """Brushable parallel coordinates over the representation.

    Plotly's parallel coordinates carry no per-line hover, so the supply detail
    lives on the 3-D page. What this view is for is filtering: drag a range on any
    axis and everything outside it greys out.
    """
    fig = go.Figure(
        go.Parcoords(
            line={
                "color": front[CONCENTRATION].to_numpy() * 100,
                "colorscale": [[0, "#14406f"], [0.5, "#2a78d6"], [1, "#9cc1ec"]],
                "showscale": True,
                "colorbar": {
                    "title": {"text": "Max share %", "side": "right"},
                    "x": 1.02,
                },
            },
            dimensions=[
                {"label": "Total cost (€M)", "values": front[COST].to_numpy() / 1000},
                {
                    "label": "Transport (€M)",
                    "values": front[TRANSPORT].to_numpy() / 1000,
                },
                {
                    "label": "Max source share (%)",
                    "values": front[CONCENTRATION].to_numpy() * 100,
                },
                {"label": "Regions used", "values": front["regions_used"].to_numpy()},
            ],
        )
    )
    fig.update_layout(
        **_layout(
            "Trade-offs across the representation",
            "Drag a range on any axis to filter the set down to a shortlist.",
        ),
        margin={"l": 90, "r": 110, "t": 90, "b": 50},
        height=620,
    )
    fig.write_html(path, include_plotlyjs=True, full_html=True)
    return path
