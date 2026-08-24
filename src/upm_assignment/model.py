"""The allocation model: a transportation LP with a blending constraint.

Decision variable ``x[s, m]`` is the volume (1,000 m3) shipped from source ``s``
to mill ``m``.

    minimise    sum_{s,m} delivered_cost[s,m] * x[s,m]        -> EUR 1,000
    subject to  sum_s x[s,m]  ==  demand[m]                   for each mill
                sum_m x[s,m]  <=  available[s]                for each source
                x[s,m]        <=  capacity[s,m]               for each route
                sum_s (softwood[s] - min_softwood[m]) * x[s,m] >= 0   for each mill

The softwood requirement is stated in the brief as a ratio -- the share averaged
over everything delivered to a mill must clear a floor:

    sum_s softwood[s] * x[s,m] / sum_s x[s,m]  >=  min_softwood[m]

A ratio of decision variables is not linear. The denominator is a positive linear
expression, though (it equals demand[m] > 0 by the mill constraint), so both sides
can be multiplied through by it: the inequality direction is preserved and the
result is linear. Rearranged, each unit shipped on route (s, m) carries a softwood
*surplus* of (softwood[s] - min_softwood[m]) -- positive for regions richer than
the mill's floor, negative for regions poorer -- and the constraint says the
surpluses must at least cancel the deficits.

Keeping the model linear is the point: the optimum is global, and shadow prices
come for free.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pulp

from upm_assignment.data import Case

# Volumes below this (1,000 m3) are solver noise rather than a real shipment.
TOLERANCE = 1e-6


@dataclass(frozen=True)
class Solution:
    """The optimal plan for one :class:`Case`, plus the duals that explain it."""

    case: Case
    status: str
    total_cost: float  # EUR 1,000
    allocation: dict[tuple[str, str], float]  # (source, mill) -> 1,000 m3
    # Cost saved (EUR 1,000) per extra 1,000 m3 of availability in a region.
    source_duals: dict[str, float]
    # For a route at its capacity: cost saved per extra 1,000 m3 of capacity.
    # For an unused route: minus its reduced cost, i.e. how much cheaper delivery
    # would have to become before using it at all.
    route_duals: dict[tuple[str, str], float]
    # Cost of the marginal 1,000 m3 delivered to a mill (EUR 1,000).
    mill_duals: dict[str, float]
    # Cost added (EUR 1,000) per unit of extra softwood surplus demanded at a mill.
    # See softwood_cost_per_point() for the form worth quoting to management.
    softwood_duals: dict[str, float]
    flexibility: dict[tuple[str, str], tuple[float, float]] = field(
        default_factory=dict
    )

    @property
    def is_optimal(self) -> bool:
        return self.status == "Optimal"

    @property
    def total_volume(self) -> float:
        return sum(self.allocation.values())

    @property
    def avg_delivered_cost(self) -> float:
        """EUR/m3 averaged over all delivered volume."""
        return self.total_cost / self.total_volume

    def shipments(self, threshold: float = TOLERANCE) -> dict[tuple[str, str], float]:
        """Only the routes actually used, for readable reporting."""
        return {k: v for k, v in self.allocation.items() if v > threshold}

    def source_usage(self) -> dict[str, float]:
        return {
            s: sum(v for (src, _), v in self.allocation.items() if src == s)
            for s in self.case.source_names
        }

    def mill_softwood_share(self) -> dict[str, float]:
        """Realised softwood share of the wood actually delivered to each mill."""
        softwood = self.case.softwood
        shares = {}
        for m in self.case.mill_names:
            delivered = sum(v for (_, mill), v in self.allocation.items() if mill == m)
            sw = sum(
                softwood[s] * v for (s, mill), v in self.allocation.items() if mill == m
            )
            shares[m] = sw / delivered if delivered else 0.0
        return shares


@dataclass
class Model:
    """The built LP plus handles on its variables and constraints.

    Constraint objects are kept by their real names because PuLP rewrites names
    containing spaces, which would make ``prob.constraints["supply_North Karelia"]``
    a lookup error rather than a dual.
    """

    problem: pulp.LpProblem
    x: dict[tuple[str, str], pulp.LpVariable]
    demand_c: dict[str, pulp.LpConstraint]
    supply_c: dict[str, pulp.LpConstraint]
    softwood_c: dict[str, pulp.LpConstraint]


def build(case: Case) -> Model:
    """Construct the LP. Separated from solving so the model can be inspected."""
    sources, mills = case.source_names, case.mill_names
    available, capacity = case.available, case.capacity
    demand, min_sw, softwood = case.demand, case.min_softwood, case.softwood
    cost = case.delivered_cost

    prob = pulp.LpProblem("wood_allocation", pulp.LpMinimize)

    # Route capacity enters as a variable upper bound rather than an explicit
    # constraint row; the reduced cost at the bound is its marginal value.
    x = {
        (s, m): pulp.LpVariable(f"x_{s}_{m}", lowBound=0, upBound=capacity[s, m])
        for s in sources
        for m in mills
    }

    prob += pulp.lpSum(cost[s, m] * x[s, m] for s in sources for m in mills)

    demand_c, supply_c, softwood_c = {}, {}, {}
    for m in mills:
        demand_c[m] = pulp.lpSum(x[s, m] for s in sources) == demand[m]
        prob += demand_c[m]
    for s in sources:
        supply_c[s] = pulp.lpSum(x[s, m] for m in mills) <= available[s]
        prob += supply_c[s]
    for m in mills:
        softwood_c[m] = (
            pulp.lpSum((softwood[s] - min_sw[m]) * x[s, m] for s in sources) >= 0
        )
        prob += softwood_c[m]

    return Model(prob, x, demand_c, supply_c, softwood_c)


def solve(case: Case, with_flexibility: bool = False) -> Solution:
    """Solve the LP and collect the allocation, duals and (optionally) route ranges."""
    model = build(case)
    model.problem.solve(pulp.PULP_CBC_CMD(msg=False))
    status = pulp.LpStatus[model.problem.status]
    if status != "Optimal":
        raise RuntimeError(f"solver returned {status!r} for {case.label!r}")

    total_cost = float(pulp.value(model.problem.objective))
    solution = Solution(
        case=case,
        status=status,
        total_cost=total_cost,
        allocation={k: float(v.value() or 0.0) for k, v in model.x.items()},
        # Signs are normalised so every dual reads as "EUR 1,000 saved per extra
        # unit of the resource"; verified against finite differences in verify_marginals().
        source_duals={s: -float(c.pi or 0.0) for s, c in model.supply_c.items()},
        mill_duals={m: float(c.pi or 0.0) for m, c in model.demand_c.items()},
        softwood_duals={m: float(c.pi or 0.0) for m, c in model.softwood_c.items()},
        route_duals={k: -float(v.dj or 0.0) for k, v in model.x.items()},
        flexibility=route_flexibility(case, total_cost) if with_flexibility else {},
    )
    check_solution(solution)
    return solution


def check_solution(solution: Solution, tol: float = 1e-6) -> None:
    """Re-verify every constraint from the allocation alone, ignoring the solver.

    The solver reporting "Optimal" is a claim about its own internal state. This
    recomputes the four constraint families directly from the numbers we are about
    to put in front of management.

    ``tol`` is relative to the magnitude being compared. CBC routinely returns a
    volume a few parts in 1e8 outside a bound, which is arithmetic, not a violation;
    a genuine violation in this problem would be of order 1 (1,000 m3).
    """
    case = solution.case
    alloc = solution.allocation
    softwood, min_sw = case.softwood, case.min_softwood

    def slack(magnitude: float) -> float:
        return tol * max(1.0, abs(magnitude))

    for (s, m), v in alloc.items():
        if v < -slack(case.capacity[s, m]):
            raise AssertionError(f"negative shipment on {s} -> {m}: {v}")
        if v > case.capacity[s, m] + slack(case.capacity[s, m]):
            raise AssertionError(
                f"route {s} -> {m} ships {v} above capacity {case.capacity[s, m]}"
            )

    for m, required in case.demand.items():
        delivered = sum(v for (_, mill), v in alloc.items() if mill == m)
        if abs(delivered - required) > slack(required):
            raise AssertionError(f"{m} receives {delivered}, requires {required}")

    for s, limit in case.available.items():
        used = sum(v for (src, _), v in alloc.items() if src == s)
        if used > limit + slack(limit):
            raise AssertionError(f"{s} supplies {used} above availability {limit}")

    for m, floor in min_sw.items():
        surplus = sum(
            (softwood[s] - floor) * v for (s, mill), v in alloc.items() if mill == m
        )
        if surplus < -slack(case.demand[m]):
            raise AssertionError(f"{m} misses its softwood floor by {-surplus}")

    recomputed = sum(case.delivered_cost[k] * v for k, v in alloc.items())
    if abs(recomputed - solution.total_cost) > 1e-4 * max(1.0, solution.total_cost):
        raise AssertionError(
            f"objective {solution.total_cost} != recomputed {recomputed}"
        )


def route_flexibility(
    case: Case, optimal_cost: float, epsilon: float = 1e-3
) -> dict[tuple[str, str], tuple[float, float]]:
    """For each route, the min and max volume it can carry at no extra cost.

    Transportation LPs frequently have several allocations that tie at the optimal
    cost. Where the range is wide the plan is a *choice*, not a requirement -- worth
    knowing before presenting one specific matrix as "the" answer, and before
    comparing against an independently built model that may land on a different tie.

    ``epsilon`` is the absolute cost slack (EUR 1,000) allowed while re-optimising.
    It cannot be zero -- CBC's own precision would then make the restricted problems
    infeasible -- so every range carries a little width from the slack itself. Use
    :func:`alternative_optima` to filter that noise out.
    """
    budget = optimal_cost + epsilon
    cost = case.delivered_cost
    bounds: dict[tuple[str, str], list[float]] = {}

    for sense in (pulp.LpMinimize, pulp.LpMaximize):
        for s in case.source_names:
            for m in case.mill_names:
                model = build(case)
                x = model.x
                model.problem += (
                    pulp.lpSum(
                        cost[a, b] * x[a, b]
                        for a in case.source_names
                        for b in case.mill_names
                    )
                    <= budget,
                    "hold_cost",
                )
                model.problem.setObjective(x[s, m])
                model.problem.sense = sense
                model.problem.solve(pulp.PULP_CBC_CMD(msg=False))
                bounds.setdefault((s, m), []).append(float(x[s, m].value() or 0.0))

    return {k: (min(v), max(v)) for k, v in bounds.items()}


def alternative_optima(
    solution: Solution, min_width: float = 0.5
) -> dict[tuple[str, str], tuple[float, float]]:
    """Routes whose volume can genuinely move without changing total cost.

    Filters :attr:`Solution.flexibility` down to ranges wider than ``min_width``
    (1,000 m3), which discards the sub-unit widths that come from the solver slack
    rather than from real degeneracy.
    """
    return {
        k: (lo, hi)
        for k, (lo, hi) in solution.flexibility.items()
        if hi - lo > min_width
    }


def softwood_cost_per_point(solution: Solution) -> dict[str, float]:
    """What one extra percentage point of softwood floor costs, in EUR/m3 delivered.

    Raising mill m's floor by d tightens the constraint by d * demand[m] units of
    surplus, so the cost rises by pi * d * demand[m] (EUR 1,000). Divided by the
    mill's volume, that is simply pi * d in EUR/m3 -- but the derivation is worth
    keeping explicit, because it is the number management actually cares about:
    the price of the quality specification.
    """
    return {m: pi * 0.01 for m, pi in solution.softwood_duals.items()}


def verify_marginals(
    solution: Solution, delta: float = 1.0, tol: float = 1e-3
) -> list[dict[str, object]]:
    """Re-derive every shadow price by finite difference and compare.

    A dual is only worth quoting if its sign and magnitude mean what the write-up
    says they mean. This re-solves the LP with each resource perturbed by ``delta``
    and checks the realised cost change against the predicted one. It deliberately
    covers all three families -- region availability, route capacity and the
    softwood floors -- because in this instance availability happens not to bind,
    so checking it alone would compare zero against zero and prove nothing.

    ``tol`` is absolute and loose relative to the duals themselves: a finite
    difference subtracts two objective values of order 7e4, so CBC's own solve
    tolerance leaves noise of order 1e-4 in the result. Anything larger than that
    is a modelling error, not arithmetic.
    """
    from upm_assignment.data import bump_capacity, scale_availability, set_min_softwood

    case = solution.case
    base_cost = solution.total_cost
    checks: list[dict[str, object]] = []

    def record(kind: str, name: str, predicted: float, perturbed_case: Case) -> None:
        actual = (base_cost - solve(perturbed_case).total_cost) / delta
        checks.append(
            {"kind": kind, "name": name, "predicted": predicted, "measured": actual}
        )
        if abs(actual - predicted) > tol:
            raise AssertionError(
                f"{kind} marginal mismatch for {name}: "
                f"reported {predicted}, measured {actual}"
            )

    for s in case.source_names:
        base = case.available[s]
        record(
            "availability",
            s,
            solution.source_duals[s],
            scale_availability(case, s, (base + delta) / base, f"+{delta} {s}"),
        )

    # Only routes at capacity have a capacity marginal; for an unused route the
    # dual is a reduced cost and extra capacity is worth nothing, which the
    # finite difference confirms.
    for (s, m), volume in solution.allocation.items():
        at_capacity = volume > case.capacity[s, m] - TOLERANCE
        record(
            "route capacity",
            f"{s} -> {m}",
            solution.route_duals[s, m] if at_capacity else 0.0,
            bump_capacity(case, s, m, delta, f"+{delta} cap {s}->{m}"),
        )

    # Raising a floor by d tightens the constraint by d * demand, so the predicted
    # cost change is -pi * d * demand per unit of d.
    step = 0.001
    for m in case.mill_names:
        floor = case.min_softwood[m]
        predicted = -solution.softwood_duals[m] * step * case.demand[m] / delta
        record(
            "softwood floor",
            m,
            predicted,
            set_min_softwood(case, m, floor + step, f"{m} floor +{step}"),
        )

    return checks
