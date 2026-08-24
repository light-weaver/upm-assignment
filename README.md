# Wood sourcing and mill allocation

Solution to the Advanced Analytics take-home case: recommend how to allocate wood from eight
sourcing regions to three pulp mills at minimum delivered cost, subject to volume, availability,
route capacity and softwood-quality constraints.

**Read [SUMMARY.md](SUMMARY.md) first** — that is the management-facing deliverable.
[AI_USE.md](AI_USE.md) records how generative AI was used.

## Reproducing the analysis

```sh
uv sync
uv run python run_analysis.py    # solve, verify, regenerate outputs/
./build_pdf.sh                   # render SUMMARY.md -> SUMMARY.pdf (needs pandoc + pdflatex)
```

The analysis runs in a few seconds and regenerates everything in `outputs/` from the source
workbook. No manual steps; every number quoted in the summary comes from a file this produces.

`build_pdf.sh` produces the 2-page A4 PDF the brief asks for, and warns if a change has pushed it
over the limit.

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

The quality requirement is stated as a ratio — the softwood share averaged over everything
delivered to a mill — which is not linear. The denominator is a positive linear expression
(it equals `demand[m]`), so multiplying through preserves the inequality and linearises it. Read
the result as a surplus balance: each unit from source `s` carries `softwood[s] − min_softwood[m]`
of surplus, positive for regions richer than the floor and negative for poorer ones, and the
surpluses must cancel the deficits. Since demand is fixed it is equivalently
`Σ softwood[s]·x[s,m] ≥ min_softwood[m]·demand[m]` — "deliver at least 306 units of softwood to
Mill North" — which is the form used in the write-up.

Keeping it linear means the optimum is global and the shadow prices are exact.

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
| [run_analysis.py](run_analysis.py) | Driver — regenerates `outputs/` |
| [build_pdf.sh](build_pdf.sh) | Renders `SUMMARY.md` to the submitted 2-page PDF |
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
  allocation is not mistaken for the only answer. There is one such tie in the base case; see
  SUMMARY.md §5.

Tolerances are relative to the magnitude being compared. CBC routinely returns a volume a few
parts in 10⁸ outside a bound; a real violation in this problem would be of order 1.

## Development

```sh
uv run ruff check && uv run ruff format --check && uv run pyrefly check
```
