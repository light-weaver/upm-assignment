# Wood sourcing and mill allocation: recommendation

**The three mills can be supplied for €71.8M** (€50.21/m³ delivered, 1.43M m³). What limits the
plan is **road capacity and one quality specification, not how much wood is available**. The
Kainuu downside costs **€230k (+0.32%)** and does not change the recommendation.

![Recommended allocation](outputs/fig_allocation.png){width=62%}

Eight routes carry the whole programme and four run at their capacity limit. Every region has
wood left over, and **Coastal is not used at all**.

| | Mill North | Mill Central | Mill South | **Total** |
|---|---|---|---|---|
| Volume required | 450 | 500 | 480 | **1,430** |
| Delivered unit cost | €48.33 | €50.29 | €51.90 | **€50.21** |
| Softwood required → delivered | 68% → 75.7% | 60% → **60.0%** | 45% → 48.2% | |

*Volumes in 1,000 m³. Mill Central is the only mill sitting exactly on its quality floor.*

## What is actually constraining the plan

Every constraint that binds, and what one more unit of it is worth:

| Binding constraint | Type | Marginal value |
|---|---|---|
| Mill Central, minimum softwood | Quality floor | **€5.56** per m³ of softwood content |
| Kainuu → Mill North | Road capacity | **€2.50** per m³ |
| South Karelia → Mill South | Road capacity | €2.00 per m³ |
| Savonia → Mill Central | Road capacity | €0.56 per m³ |
| Pirkanmaa → Mill South | Road capacity | €0.50 per m³ |

This is the central finding, and it is not the obvious one:

- **No region runs out of wood.** Supply exceeds demand by 25% and availability has a shadow price
  of zero everywhere. The scarce resources are roads and quality, not forest.
- **Mill Central's floor costs about €28k per percentage point.** Mill North's 68% floor, which
  looks like the demanding one, is free: the cheapest plan overshoots it at 75.7%, because the
  cheapest wood into Mill North is also the richest in softwood (Kainuu 80%, North Karelia 72%).
- **Kainuu has 220 available but only 210 of road capacity**, so 10 units of the cheapest wood in
  the system are already stranded.
- **Quality has hard ceilings, not just costs.** The maximum deliverable softwood share is 75.7%
  at Mill North, 71.6% at Mill Central and 64.1% at Mill South. Mill North is *already at its
  ceiling*. Past those points a tighter specification is not more expensive, it is impossible.
  (Charts: `outputs/fig_binding.png`, `outputs/fig_softwood_floors.png`.)

## Kainuu downside: not material

![Cost exposure to Kainuu availability](outputs/fig_kainuu_sweep.png){width=62%}

Kainuu availability 30% lower (220 → 154) raises total cost from €71.80M to **€72.03M: +€230k,
+0.32%, +€0.16/m³.** The recommendation stands, for three reasons:

1. **The response is local.** Only Mill North moves. The 56 lost units are replaced by 20 from
   North Karelia, which then hits its own road limit, and 36 from Ostrobothnia. Both are already
   in the plan, so no new supplier relationship is needed. Mills Central and South are untouched.
2. **Quality is never at risk.** Mill North's softwood share falls only from 75.7% to 74.4%, still
   6 points clear of its floor.
3. **The tail is shallow.** Losing Kainuu *entirely* costs €1.48M (+2.1%).

The sweep adds one useful number: the curve is **flat between 210 and 220**, because the road is
already full. Kainuu availability only begins to matter once it falls **more than 4.5%**.

## Risks and what I would check first

**Is "route capacity" a physical limit or a commercial one?** The whole recommendation turns on
this, and I could not settle it from the data. Four roads are full and the tightest is worth
€2.50/m³. If capacity means trucks that happen to be contracted, it can be bought, and the first
action is to add capacity on Kainuu → Mill North rather than to source differently. **This
question is worth more than the entire Kainuu scenario.**

**The softwood share of a region is treated as fixed, but it is partly a decision.** In reality
the split depends on which stands and assortments are bought. Mill Central's floor is the most
expensive constraint precisely because its supplying regions are quality-poor. If that mix can be
steered even slightly, the €28k-per-point cost falls directly.

**Procurement cost is assumed linear to a hard cap.** Real timber prices rise with volume taken
from one region. The optimum leans hard on the cheapest regions, which is exactly where a flat
price is least believable, so €71.8M is likely a floor.

**One caveat on the plan itself.** The 80 units routed Central Finland → Mill South can be
switched to Coastal → Mill South at identical cost (both €53.00/m³). The model is indifferent
between them. Central Finland leaves Mill South at 48.2% softwood rather than 45.7%, so it holds
more quality headroom for the same money, but the three-objective analysis in
[MULTIOBJECTIVE.md](MULTIOBJECTIVE.md) shows the Coastal variant carries €160k less transport, so
this is a real choice rather than an arbitrary tie-break.

---

**Method.** A linear programme minimising delivered cost over the 24 source–mill routes, subject
to mill volumes, regional availability, route capacity and each mill's softwood floor. The quality
requirement is a ratio and so not linear, but because each mill's volume is fixed it rewrites
exactly as "deliver at least 306 units of softwood to Mill North", which keeps the model a pure LP
with a global optimum and exact shadow prices. Costs are linear over the supplied ranges per the
brief, with no fixed order costs or minimum shipment sizes assumed. All 35 shadow prices were
re-derived by re-solving with perturbed inputs, and the plan re-checked against all four
constraint families outside the solver. Reproduce with `uv run python run_analysis.py`; every
number above comes from `outputs/`.
