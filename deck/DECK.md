---
title: "Wood sourcing and mill allocation"
subtitle: "Recommendation for the coming planning period"
author: "Advanced Analytics case"
date: ""
---

## Recommendation from cost minimization: supply all three mills for €71.8M

::: columns
:::: {.column width="56%"}
![](outputs/slides/fig_allocation.png){width=100%}
::::
:::: {.column width="44%"}

**€71.80M** total delivered cost, or
**€50.21/m³** across 1.43M m³.

| Mill | Volume | €/m³ | Softwood |
|:--|--:|--:|--:|
| North | 450 | 48.33 | 75.7% |
| Central | 500 | 50.29 | 60.0% |
| South | 480 | 51.90 | 48.2% |

Eight routes carry the whole programme.
**Four run at their capacity limit**
(orange). Coastal is not used at all.

::::
:::

## Roads are the limiting factor

::: columns
:::: {.column width="55%"}
![](outputs/slides/fig_binding.png){width=100%}
::::
:::: {.column width="45%"}

\small

**No region runs out of wood.** Supply
exceeds demand by 25%, and an extra cubic
metre of availability is worth **€0 in every
one of the eight regions**.

The binding limits are elsewhere:

- Mill Central's 60% softwood floor, worth
  **€5.56/m³** or about **€28k per point**
- Four roads at capacity, the tightest
  Kainuu into Mill North at **€2.50/m³**

Kainuu has **220 units** of wood volume available
but only **210 units of route capacity** to Mill North,
so 10 units of the cheapest wood in
the system are stranded before any scenario
is considered.

::::
:::

## Risk: a 30% Kainuu shortfall changes very little

::: columns
:::: {.column width="55%"}
![](outputs/slides/fig_kainuu_sweep.png){width=100%}
::::
:::: {.column width="45%"}

\small

30% less Kainuu moves cost from **€71.80M to
€72.03M**, a rise of **€230k or 0.32%**.

Three reasons the plan holds:

- **The response is local.** Kainuu −56,
  North Karelia +20, Ostrobothnia +36. Mills
  Central and South are untouched and no new
  supplier is needed.
- **Quality stays clear of the floor.** Mill
  North falls from 75.7% to 74.4%, against a
  68% requirement.
- **The tail is shallow.** Losing Kainuu
  altogether costs €1.48M, or 2.1%.

The curve is flat above 210, so a shortfall
smaller than **4.5%** costs nothing at all.

::::
:::

## Trade-off: optimizing total cost alone missed a free CO₂ saving

::: columns
:::: {.column width="52%"}
![](outputs/slides/fig_transport_vs_concentration.png){width=100%}
::::
:::: {.column width="48%"}

\small

**The chart shows transport cost**, our CO₂
proxy, because emissions track tonne-kilometres
and transport moves far more than total cost:
about 11% across the front against 1.5%.

**A free win of €160k.** Two plans tie at
€53.00/m³ delivered but split that between
purchase and haulage differently. Switching
cuts transport, and emissions, by **2.17% at
identical cost and diversification**. Cost
alone cannot tell them apart.

**Diversification, priced.** Largest
single-source share today is 16.8%.

| Target | Cost | Premium |
|:--|--:|--:|
| **≈14% (knee)** | **€72.0M** | **≈€0.2M** |
| 12.7% (most even) | €72.9M | €1.11M |

Below ≈14% the rate climbs **tenfold**.

::::
:::

## Decision, and the question to settle first

::: columns
:::: {.column width="50%"}

### Approve

Choose between three options:

- Traditional cost minimization, €71.80M
- CO2 reduction at no extra cost, €71.80M
- Diversification at €72.0M, a €0.2M premium, but a 14% reduction in the largest single-source share and comparable CO₂ cost to the traditional plan.


::::
:::: {.column width="50%"}

### Settle before implementing

**Is route capacity physical or commercial?**
Four roads are full and the tightest is worth
€2.50/m³. If it means contracted haulage, buy
more rather than re-source. This is worth more
than the entire Kainuu question.

Two assumptions carry residual risk: softwood
share is treated as fixed when it is partly a
purchasing choice, and procurement cost is
assumed linear up to a hard cap.

::::
:::

\scriptsize
**Method.** LP over 24 source–mill routes, costs linear per the brief; re-solved with three objectives for the trade-off above. Shadow prices independently re-derived, every plan re-checked outside the solver. Detail in backup slides to follow.

# Backup slides for the interview

## A1 · Method and assumptions

\small

**The model.** Decision variable `x[s,m]` = volume shipped from source `s` to mill `m`.

```
minimise    sum  cost[s,m] * x[s,m]                 total delivered cost
subject to  sum_s x[s,m]  =  demand[m]              mill supplied in full
            sum_m x[s,m] <=  available[s]           regional availability
                  x[s,m] <=  capacity[s,m]          route capacity
   sum_s softwood[s] * x[s,m] >= floor[m] * demand[m]   quality floor
```

**The one modelling step worth naming.** The quality requirement is stated as a ratio, the softwood share averaged over everything delivered, and a ratio of decisions is not linear. Because each mill's volume is fixed it rewrites exactly as the last line above, an absolute floor on softwood volume: for Mill North, 0.68 × 450 = **"deliver at least 306 units of softwood"**. The model stays a pure LP, so the optimum is global and the shadow prices are exact. Solving this model leads to the orange **Incumbent plan**.

**Assumptions.** Costs linear over the supplied ranges; no fixed order costs or minimum shipment sizes; each region's softwood share fixed; each mill supplied exactly to requirement.

## A2 · What the quality specifications cost, and their ceilings

![](outputs/slides/fig_softwood_floors.png){width=88%}

Only Mill Central's floor costs anything today. The maximum achievable softwood share is
**75.7% North · 71.6% Central · 64.1% South**. Past those points a tighter specification is infeasible. **Mill North already sits at its ceiling.**

## A3 · The full three-objective front

![](outputs/slides/fig_projections.png){width=100%}

Based on my experience with multiobjective optimization, I assumed that the model shown in
A1 is probably leaving out important trade-offs.
So I implemented a three-objective version of the problem optimizing total cost, transport cost and largest single-source share. The two- dimensional projections of the front are shown here. I used the so-called IPR algorithm to solve this. It is my own invention built for
problems like this (though albeit for more complex ones).

## A4 · Trade-offs across the representation

![](outputs/slides/fig_parallel_coordinates.png){width=78%}

The incumbent plan is not Pareto optimal. The dashed line is the same plan tie-broken for transport, which is the free move.

## A5 · How the numbers were checked

- **Data.** The workbook's delivered unit cost re-derived from procurement plus transport on all 24 routes rather than trusted.
- **Every plan.** All four constraint families and the objective recomputed from the allocation itself, independently of the solver, for the base case, every scenario and all 60 Pareto solutions.
- **Every shadow price.** All 35 re-derived by re-solving with perturbed inputs and compared against the reported duals. This covers route capacity and the quality floors, not just availability, because availability does not bind here and checking it alone would compare zero against zero.
- **Alternative optima.** The LP is indifferent on one 80-unit route choice, and the front is filtered for non-dominance. That indifference is where the free €160k was found.

## A6 · Allocation detail

| Source | Mill North | Mill Central | Mill South | Used / Available |
|:--|--:|--:|--:|--:|
| North Karelia | 240 | — | — | 240 / 280 |
| Kainuu | **210** | — | — | 210 / 220 |
| Savonia | — | **240** | — | 240 / 260 |
| Central Finland | — | 116 | 80 | 196 / 240 |
| Ostrobothnia | — | 144 | — | 144 / 210 |
| South Karelia | — | — | **220** | 220 / 230 |
| Pirkanmaa | — | — | **180** | 180 / 190 |
| Coastal | — | — | — | 0 / 160 |

**Bold** marks a route at its capacity limit. Volumes in 1,000 m³.

Under the Kainuu −30% scenario only Mill North changes: Kainuu 210 → 154, North Karelia 240 → 260, Ostrobothnia 0 → 36.
