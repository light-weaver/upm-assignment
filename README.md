# Wood sourcing and mill allocation

Solution to the Advanced Analytics take-home case: recommend how to allocate wood from eight
sourcing regions to three pulp mills at minimum delivered cost, subject to volume, availability,
route capacity and softwood-quality constraints.

**The submitted deliverable is the deck, `DECK.pdf`.** The brief allows a
maximum of 5 slides *or* 2 pages; the deck is the 5-slide option, with clearly marked backup
slides after it for interview follow-ups.

[AI_USE.md](AI_USE.md) records how generative AI was used.

## Reproducing the analysis

```sh
uv sync
uv run python run_analysis.py       # solve, verify, regenerate outputs/
uv run python run_multiobjective.py # three-objective extension -> outputs/moo/
uv run python make_slide_figures.py # figures restyled for slides -> outputs/slides/
./build_deck.sh                     # DECK.md -> DECK.pdf              <- the submission
```

The analysis runs in a few seconds and regenerates everything in `outputs/` from the source
workbook. No manual steps; every number quoted in the summary comes from a file this produces.

`build_deck.sh` renders the deck and gates on two things. `check_deck.py` asserts every headline
number on the slides still matches `outputs/`. The LaTeX log is then scanned for overfull frames,
because beamer does not error when a slide overflows, it silently pushes the content off the
bottom of the page.

The interactive views of the Pareto front are separate self-contained pages,
`outputs/moo/pareto_3d.html` and `outputs/moo/pareto_parallel.html`.

## The model

A linear programme. Decision variable `x[s,m]` is the volume (1,000 m³) shipped from source `s`
to mill `m`:

```
minimise    Σ delivered_cost[s,m] · x[s,m]                        → EUR 1,000
subject to  Σ_s x[s,m]  =  demand[m]                    each mill must be supplied in full
            Σ_m x[s,m]  ≤  available[s]                 regional availability
            x[s,m]      ≤  capacity[s,m]                route capacity
            Σ_s (softwood[s] − min_softwood[m]) · x[s,m]  ≥  0     quality floor
```

### Assumptions

Per the brief: costs linear over the supplied ranges; no fixed order costs or minimum shipment
sizes; each region's softwood share fixed; each mill supplied exactly to its requirement (never
more — extra volume only adds cost). Costs are in €/m³ and volumes in 1,000 m³ throughout, so
products are in €1,000; only the reporting layer converts to millions.

## Layout

| Path | What it is |
|---|---|
| [src/upm_assignment/data.py](src/upm_assignment/data.py) | Workbook loading, validation, and scenario derivation |
| [src/upm_assignment/model.py](src/upm_assignment/model.py) | The LP, solution checking, shadow-price verification |
| [src/upm_assignment/scenarios.py](src/upm_assignment/scenarios.py) | Downside case, sweeps, binding-constraint reporting |
| [src/upm_assignment/report.py](src/upm_assignment/report.py) | Figures and output tables |
| [src/upm_assignment/multiobjective.py](src/upm_assignment/multiobjective.py) | Three-objective DESDEO model, payoff table, IPR loop |
| [src/upm_assignment/moo_report.py](src/upm_assignment/moo_report.py) | Static figures for the Pareto front |
| [src/upm_assignment/moo_interactive.py](src/upm_assignment/moo_interactive.py) | Plotly explorer (3-D scatter + brushable parallel coordinates) |
| [run_multiobjective.py](run_multiobjective.py) | Driver — regenerates `outputs/moo/` |
| [make_slide_figures.py](make_slide_figures.py) | Re-renders the same figures at slide styling into `outputs/slides/` |
| [deck/DECK.md](deck/DECK.md) | Slide source — one file, rendered to both PDF and HTML |
| [build_deck.sh](build_deck.sh) | Builds `DECK.pdf`, gating on numbers and frame overflow |
| [check_deck.py](check_deck.py) | Asserts the deck's headline numbers match `outputs/` |
| [src/upm_assignment/moo_interactive.py](src/upm_assignment/moo_interactive.py) | Interactive 3-D scatter and parallel-coordinates pages |
| [run_analysis.py](run_analysis.py) | Driver — regenerates `outputs/` |
| `outputs/` | Generated tables (CSV), figures (PNG), `headline_metrics.json` |

## How the results are checked

The analysis does not take the solver's word for anything:

- **`validate()`** cross-checks the workbook's pre-computed delivered unit cost against
  procurement + transport on all 24 routes, and range-checks every field.
- **`check_solution()`** recomputes all four constraint families and the objective directly from
  the allocation, independently of the solver, for the base case and every scenario.
- **`verify_marginals()`** re-derives all 35 shadow prices by re-solving with perturbed inputs
  and asserts they match the reported duals. It covers route capacity and the quality floors, not
  just availability — availability does not bind here, so checking it alone would compare zero
  against zero and prove nothing.
- **`alternative_optima()`** reports where the LP is genuinely indifferent, so a single printed
  allocation is not mistaken for the only answer.

The three-objective extension reuses the same machinery: every allocation IPR returns is passed
through `check_solution()`, the ideal vector it computes is cross-checked against the
independently built PuLP model, and the final set is filtered for non-dominance with `moocore`.

Tolerances are relative to the magnitude being compared. CBC routinely returns a volume a few
parts in 10⁸ outside a bound; a real violation in this problem would be of order 1.

## Development

```sh
uv run ruff check && uv run ruff format --check && uv run pyrefly check
```
