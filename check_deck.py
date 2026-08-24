"""Assert the headline numbers quoted in the deck match the generated outputs.

    uv run python check_deck.py

The deck is the submitted deliverable, so a number that drifts out of step with
the analysis is a real failure rather than a cosmetic one. This checks the figures
that actually carry the argument; it is not a full parse of the prose.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent
DECK = ROOT / "deck" / "DECK.md"


def main() -> int:
    base = json.loads((ROOT / "outputs" / "headline_metrics.json").read_text())
    moo = json.loads((ROOT / "outputs" / "moo" / "moo_headline.json").read_text())
    text = DECK.read_text(encoding="utf8")

    scenario_pct = base["scenario_cost_delta_pct"]
    diversified = moo["full_diversification"]
    saving = moo["free_transport_saving"]

    # Match on the value as it is written, not on surrounding wording: the point
    # is that every figure on a slide traces to outputs/, and the prose around it
    # should be free to change without failing the build.
    expected = [
        ("base total cost", f"€{base['base_total_cost_keur'] / 1000:.2f}M"),
        ("base unit cost", f"€{base['base_avg_unit_cost_eur_m3']:.2f}/m³"),
        ("scenario delta", f"€{base['scenario_cost_delta_keur']:.0f}k"),
        ("scenario pct", f"{scenario_pct:.2f}%"),
        ("free transport saving", f"€{saving['saving_keur']:.0f}k"),
        ("free saving pct", f"{saving['saving_pct']:.2f}%"),
        ("full diversification cost", f"€{diversified['cost'] / 1000:.1f}M"),
        (
            "full diversification premium",
            f"€{diversified['cost_premium_keur'] / 1000:.2f}M",
        ),
    ]

    failures = [
        f"  {label}: expected {needle!r} in the deck, not found"
        for label, needle in expected
        if needle not in text
    ]

    # The knee moves slightly between runs because the front is a stochastic
    # sample, so the deck quotes it rounded. Check the rounded claim rather than
    # an exact string, otherwise a rerun would fail the build for no real reason.
    knee = moo["knee"]
    if round(knee["concentration"] * 100) != 14:
        failures.append(
            f"  knee concentration: deck says ~14%, outputs say "
            f"{knee['concentration'] * 100:.2f}%"
        )
    if round(knee["premium_keur"] / 1000, 1) != 0.2:
        failures.append(
            f"  knee premium: deck says ~€0.2M, outputs say "
            f"€{knee['premium_keur'] / 1000:.2f}M"
        )
    if knee["premium_pct"] >= 0.3:
        failures.append(
            f"  knee premium: deck says under 0.3%, outputs say "
            f"{knee['premium_pct']:.2f}%"
        )

    if failures:
        print("Deck numbers are out of step with outputs/:")
        print("\n".join(failures))
        return 1

    print(f"deck numbers consistent with outputs/ ({len(expected)} checked)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
