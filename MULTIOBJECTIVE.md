# Three-objective extension: what else the sourcing plan could optimise

*Extension beyond the assignment brief. The on-brief answer is the submitted deck;
nothing here changes it.*

The recommended plan minimises delivered cost alone. Two other quantities in this data
genuinely conflict with cost, so this reformulates the same feasible set with three
objectives and generates a representation of the Pareto front:

| | Objective | Why it belongs |
|---|---|---|
| `f_cost` | Total delivered cost (€) | The brief's objective |
| `f_transport` | Transport cost (€) | Proxy for tonne-km, i.e. CO₂ |
| `f_conc` | Largest share of supply from any one region | Diversification, the risk the Kainuu scenario probes |

`f_conc` is a minimax, entering through the standard epigraph reformulation, so the model
stays linear and every point on the front is exact.

## Two findings

### 1. The recommended plan leaves a free CO₂ saving on the table

The cost optimum is **not unique**. There is an 80-unit tie at
Mill South between Central Finland and Coastal, both at €53.00/m³ delivered. The three-objective
view shows those two ties are *not* equivalent:

| | Cost | Transport | Concentration |
|---|---|---|---|
| Recommended plan (Central Finland → Mill South) | €71.804M | €7.371M | 16.78% |
| Same cost, tie-broken for transport (Coastal → Mill South) | €71.804M | **€7.211M** | 16.78% |

**€160k less transport, 2.17%, for exactly the same money and the same diversification.**
Central Finland and Coastal cost the same delivered, but the cost splits differently: Coastal is
dearer to buy (€48 vs €46/m³) and cheaper to move (€5.00 vs €7.00/m³). Cost alone cannot see the
difference. Transport cost stands in for CO₂ here, since emissions track tonne-kilometres, so the
saving is an emissions saving as much as a haulage one.

This does not make the cost-only recommendation wrong. It chose Central Finland on stated grounds,
that it leaves Mill South at 48.2% softwood rather than 45.7%. That is now a priced choice:
**2.5 points of softwood headroom against 2.17% of transport emissions.** It belongs with the
business rather than in a tie-break rule.

### 2. Most of the available diversification is nearly free; the last part is not

![What diversification costs](outputs/moo/fig_cost_vs_concentration.png)

The incumbent draws 16.78% of total supply from its largest region. The most even split this
supply base admits is 12.69% (near-perfect, since 1/8 = 12.5%). The cost of moving between them
is **strongly non-linear**:

The exchange rate for concentration climbs by more than an order of magnitude along the curve.
Near the incumbent it costs a few tens of thousands of euro per percentage point removed; below
about 14% it runs into the hundreds of thousands, and at the extreme it exceeds €1M per point.
`outputs/moo/fig_cost_vs_concentration.png` carries the exact curve.

So the shape of the recommendation is clear:

- **The knee of the curve sits near 14% concentration, at a premium under €0.2M (0.3% of
  budget).** That is roughly two-thirds of the available diversification for a rounding error.
- Going the rest of the way, to 12.69%, costs close to **€1.1M in total**, several times more for
  less movement.
- Full diversification costs **€1.106M (+1.54%)** in total.

Every point on the front uses all eight regions, including Coastal, which the cost-optimal plan
leaves entirely unused.

## Where the incumbent sits

![The front from every angle](outputs/moo/fig_projections.png)

Left panel: on cost versus concentration the incumbent is an endpoint, because the cheapest plan
is also the most concentrated one. Middle and right: it sits visibly **off** the front, which is
finding 1 above, and the arrow marks the free move.

The right-hand panel also settles a question worth asking of any three-objective problem: cost and
transport are near-collinear, so **the front is effectively two-dimensional.** There is no genuine
three-way tension here. The real decision is a single trade-off, cost against diversification,
with transport almost entirely along for the ride.

![Trade-offs across the representation](outputs/moo/fig_parallel_coordinates.png)

**Interactive versions.** `outputs/moo/pareto_3d.html` is a rotatable scatter of the three
objectives. Hovering any point shows its objective values and the full source-to-mill supply plan,
so a solution can be read straight off the chart rather than looked up in the CSV.
`outputs/moo/pareto_parallel.html` is brushable parallel coordinates: drag a range on any axis to
filter the set down to a shortlist without anyone having to commit to weights first.

Three plans are marked on both pages: the **incumbent** cost-optimal plan, the **free tie-break**
that costs the same and carries €160k less transport, and the **knee**, which is the recommended
plan. Both pages are self-contained and work offline.

## Candidate plans

Only the anchors are quoted here. Intermediate points shift between runs because the front is a
stochastic sample, so listing them to the euro would imply a precision the method does not have.

| Plan | Max single-source share | Total cost | Premium vs incumbent |
|---|---|---|---|
| Incumbent (cost-optimal) | 16.78% | €71.804M | none |
| Tie-broken for transport | 16.78% | €71.804M | **€0**, and €160k less transport |
| **Knee of the curve** | **≈14%** | **≈€72.0M** | **under €0.2M (0.3%)** |
| Most even split possible | 12.69% | €72.910M | +€1.106M (+1.54%) |

The two extremes and the tie-break are exact, since each is a single-objective or lexicographic
optimum. The knee is quoted rounded for the same reason the intermediate rows are omitted.

If a single plan has to be named: **take the free tie-break, then buy diversification down to the
knee at about 14%.** Together that is under 0.3% of spend, cutting the largest single-source
dependency by roughly a third and the transport bill by 1.1%, and it stops before the curve turns
steep.

## Caveats

**The nadir is estimated, not a bound.** The ideal is exact: each component is a true
single-objective optimum, and all three were cross-checked against an independently built PuLP
model. The nadir comes from a payoff table, which can contain weakly Pareto optimal rows. One of
ours does, and it initially overstated the cost of full diversification as +3.3% when the true
figure is +1.54%. Numbers taken from a payoff table rather than from the front itself deserve
suspicion.

**Concentration needed special handling.** The epigraph variable `z` is only pinned to the true
maximum share in the row where it is being minimised; elsewhere the solver leaves it at its upper
bound. Taken naively that puts the concentration nadir at 1.0 instead of ~0.17, which stretches
the reference-point plane so far that the algorithm prunes every search direction and fails
outright. Every payoff-table entry here is therefore recomputed from the shipped volumes rather
than read off the solver.

**The representation is a sample, not the front.** IPR starts from a random reference point, so
repeated runs give different but equally valid sets of points. The bounds, the shape and the
conclusions are stable across runs; the individual solutions, including the exact knee, are not.
That is why the deck quotes the knee rounded.

**Concentration is one risk measure among several.** "Largest single-source share" says nothing
about which region is large, or whether two regions share a common risk such as weather, road
access or a single contractor. A measure weighted by actual regional risk would be more useful,
and would need data the case does not contain.

---

**Method.** Three-objective LP built with DESDEO 2 (`desdeo.problem`), front generated by the
Iterative Pareto Representer (`desdeo.tools.iterative_pareto_representer`) with Gurobi as the
exact solver: 60 achievement-scalarizing subproblems, each solved to optimality, with reference
points chosen to maximise spread. Every returned allocation is re-checked against all four
constraint families by the single-objective code's own `check_solution()`, and the set is
filtered for non-dominance with `moocore`. Reproduce with `uv run python run_multiobjective.py`.
