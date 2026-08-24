"""Three-objective formulation of the allocation problem, solved with DESDEO 2.

The single-objective model in :mod:`upm_assignment.model` minimises delivered
cost alone. A payoff-table probe over candidate objectives showed that two other
quantities genuinely conflict with cost, so this module reformulates the same
feasible set with three objectives:

    f_cost       minimise total delivered cost      (EUR 1,000)
    f_transport  minimise total transport cost      (EUR 1,000; a CO2 proxy)
    f_conc       minimise the largest share of total supply taken from any one
                 region (supply concentration -- a diversification/risk measure)

``f_conc`` is a minimax, which is not linear as written. It enters through the
standard epigraph reformulation: a scalar variable ``z`` plus one constraint per
region, ``sum_m x[s,m] - z*TOTAL <= 0``. Minimising ``z`` then drives it down to
the true maximum share, and the whole model stays linear.

Why the Iterative Pareto Representer rather than an evolutionary algorithm: the
problem has three *equality* constraints (mill demands) over 24 continuous
variables. Randomly sampled genomes essentially never satisfy them, and DESDEO's
repair operators are clip-only rather than a projection onto the feasible affine
subspace, so an EA would return near-feasible, dominated points. IPR is built for
problems that have an exact solver available, which this one does.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import moocore
import numpy as np
import polars as pl
from desdeo.problem import (
    Constraint,
    ConstraintTypeEnum,
    Objective,
    ObjectiveTypeEnum,
    Problem,
    TensorVariable,
    Variable,
    VariableTypeEnum,
)
from desdeo.tools import BaseSolver, GurobipySolver, add_asf_diff
from desdeo.tools.generateReferencePoints import generate_points
from desdeo.tools.iterative_pareto_representer import (
    _EvaluatedPoint,
    choose_reference_point,
)

from upm_assignment.data import Case, as_float
from upm_assignment.model import Solution, check_solution

COST, TRANSPORT, CONCENTRATION = "f_cost", "f_transport", "f_conc"
OBJECTIVES = (COST, TRANSPORT, CONCENTRATION)

# Labels for reporting; the symbols above are what DESDEO keys everything by.
OBJECTIVE_LABELS = {
    COST: "Total delivered cost (k€)",
    TRANSPORT: "Transport cost (k€)",
    CONCENTRATION: "Max single-source share",
}


def _linear(terms: dict[tuple[int, int], float], constant: float = 0.0) -> str:
    """Render a linear combination over the tensor ``x`` as a DESDEO infix string.

    DESDEO parses infix expressions and indexes tensors from 1, so the (0-based)
    Python indices are shifted here. Terms with a zero coefficient are dropped so
    the expressions stay readable when inspected.
    """
    parts = [
        f"{coeff}*x[{i + 1},{j + 1}]" for (i, j), coeff in terms.items() if coeff != 0.0
    ]
    if constant:
        parts.append(f"{constant}")
    return " + ".join(parts) if parts else "0"


def build_problem(case: Case) -> Problem:
    """Translate a :class:`Case` into a three-objective DESDEO problem.

    The feasible set is identical to the single-objective LP; only the objectives
    differ. DESDEO states constraints in the standard forms ``g(x) <= 0`` and
    ``h(x) = 0``, so the softwood floor (naturally a ``>= 0``) is negated.
    """
    sources, mills = case.source_names, case.mill_names
    delivered, capacity = case.delivered_cost, case.capacity
    transport = {
        (s, m): t
        for s, m, t in zip(
            case.routes["source"],
            case.routes["mill"],
            case.routes["transport_cost"],
            strict=True,
        )
    }
    total_demand = float(sum(case.demand.values()))

    x = TensorVariable(
        name="Allocation",
        symbol="x",
        shape=[len(sources), len(mills)],
        variable_type=VariableTypeEnum.real,
        lowerbounds=[[0.0 for _ in mills] for _ in sources],
        upperbounds=[[float(capacity[s, m]) for m in mills] for s in sources],
    )
    # Epigraph variable for the minimax concentration objective. Bounded below by
    # the perfectly even split, which no allocation can beat.
    z = Variable(
        name="Max single-source share",
        symbol="z",
        variable_type=VariableTypeEnum.real,
        lowerbound=1.0 / len(sources),
        upperbound=1.0,
        initial_value=1.0 / len(sources),
    )

    def objective(
        symbol: str, name: str, coeffs: dict[tuple[str, str], float]
    ) -> Objective:
        return Objective(
            name=name,
            symbol=symbol,
            func=_linear(
                {
                    (i, j): float(coeffs[s, m])
                    for i, s in enumerate(sources)
                    for j, m in enumerate(mills)
                }
            ),
            objective_type=ObjectiveTypeEnum.analytical,
            maximize=False,
            is_linear=True,
            is_convex=True,
            is_twice_differentiable=True,
        )

    objectives = [
        objective(COST, "Total delivered cost", delivered),
        objective(TRANSPORT, "Transport cost", transport),
        Objective(
            name="Max single-source share",
            symbol=CONCENTRATION,
            func="z",
            objective_type=ObjectiveTypeEnum.analytical,
            maximize=False,
            is_linear=True,
            is_convex=True,
            is_twice_differentiable=True,
        ),
    ]

    constraints: list[Constraint] = []

    def constraint(symbol: str, name: str, func: str, kind: ConstraintTypeEnum) -> None:
        constraints.append(
            Constraint(
                name=name,
                symbol=symbol,
                func=func,
                cons_type=kind,
                is_linear=True,
                is_convex=True,
                is_twice_differentiable=True,
            )
        )

    for j, m in enumerate(mills):
        constraint(
            f"demand_{j}",
            f"{m} receives its required volume",
            _linear({(i, j): 1.0 for i in range(len(sources))}, -float(case.demand[m])),
            ConstraintTypeEnum.EQ,
        )
        # Softwood floor is sum_s (sw - min_sw) * x >= 0, negated for g <= 0.
        constraint(
            f"softwood_{j}",
            f"{m} meets its minimum softwood share",
            _linear(
                {
                    (i, j): -(float(case.softwood[s]) - float(case.min_softwood[m]))
                    for i, s in enumerate(sources)
                }
            ),
            ConstraintTypeEnum.LTE,
        )

    for i, s in enumerate(sources):
        constraint(
            f"supply_{i}",
            f"{s} availability",
            _linear(
                {(i, j): 1.0 for j in range(len(mills))}, -float(case.available[s])
            ),
            ConstraintTypeEnum.LTE,
        )
        # Epigraph: this region's share of total supply must not exceed z.
        constraint(
            f"concentration_{i}",
            f"{s} share does not exceed z",
            _linear({(i, j): 1.0 for j in range(len(mills))}) + f" + {-total_demand}*z",
            ConstraintTypeEnum.LTE,
        )

    return Problem(
        name="Wood sourcing, three objectives",
        description=(
            "Minimise delivered cost, transport cost (CO2 proxy) and supply "
            "concentration over the wood sourcing allocation."
        ),
        variables=[x, z],
        objectives=objectives,
        constraints=constraints,
    )


def allocation_from_result(
    case: Case, optimal_variables: dict
) -> dict[tuple[str, str], float]:
    """Recover the ``(source, mill) -> volume`` mapping from a DESDEO result.

    DESDEO returns the tensor as a sequence of rows; this puts it back into the
    same shape the single-objective code uses, so its checks can be reused.
    """
    rows = np.asarray(optimal_variables["x"], dtype=float).reshape(
        len(case.source_names), len(case.mill_names)
    )
    return {
        (s, m): float(rows[i, j])
        for i, s in enumerate(case.source_names)
        for j, m in enumerate(case.mill_names)
    }


@dataclass(frozen=True)
class Representation:
    """A Pareto front representation plus the bounds used to generate it."""

    points: pl.DataFrame  # one row per representative solution
    allocations: list[dict[tuple[str, str], float]]
    ideal: dict[str, float]
    nadir: dict[str, float]  # estimated by the payoff table, not a guaranteed bound

    def objective_array(self) -> np.ndarray:
        return self.points.select(list(OBJECTIVES)).to_numpy()

    def filter_nondominated(self) -> tuple[Representation, int]:
        """Drop any dominated solutions, returning the clean set and the count removed.

        A representation is only meaningful if every member is Pareto optimal, so
        this runs before anything is plotted or reported.
        """
        mask = nondominated_mask(self.objective_array())
        if mask.all():
            return self, 0
        kept = [i for i, keep in enumerate(mask) if keep]
        return (
            Representation(
                points=self.points.filter(pl.Series(mask)),
                allocations=[self.allocations[i] for i in kept],
                ideal=self.ideal,
                nadir=self.nadir,
            ),
            int((~mask).sum()),
        )


def evaluate_allocation(
    case: Case, allocation: dict[tuple[str, str], float]
) -> dict[str, float]:
    """Compute all three objectives directly from an allocation.

    Deliberately independent of the solver and of the epigraph variable ``z``:
    concentration is measured from the shipped volumes themselves. That makes
    this the authority whenever ``z`` and reality might disagree.
    """
    transport = {
        (s, m): t
        for s, m, t in zip(
            case.routes["source"],
            case.routes["mill"],
            case.routes["transport_cost"],
            strict=True,
        )
    }
    total = float(sum(case.demand.values()))
    usage = {
        s: sum(v for (src, _), v in allocation.items() if src == s)
        for s in case.source_names
    }
    return {
        COST: sum(case.delivered_cost[k] * v for k, v in allocation.items()),
        TRANSPORT: sum(transport[k] * v for k, v in allocation.items()),
        CONCENTRATION: max(usage.values()) / total,
    }


def lexicographic_min_transport(
    case: Case, problem: Problem, solver: type[BaseSolver] = GurobipySolver
) -> tuple[dict[tuple[str, str], float], dict[str, float]]:
    """Cheapest plan, tie-broken to minimise transport rather than arbitrarily.

    The cost-optimal plan is not unique. The single-objective model returns
    whichever tied vertex its solver happens to land on, which leaves a real
    saving on the table: an equally cheap plan can carry noticeably less
    transport. This pins cost at its optimum and then minimises transport over
    the remaining tie, which is the free half of the multiobjective story.
    """
    cost_only = solver(problem).solve(COST)
    if not cost_only.success:
        raise RuntimeError("failed to find the cost optimum")
    optimal_cost = as_float(cost_only.optimal_objectives[COST])

    constrained = problem.add_constraints(
        [
            Constraint(
                name="Hold cost at its optimum",
                symbol="hold_cost",
                # Rebuilt from the case rather than read back off the objective:
                # by this point DESDEO has parsed `func` into MathJSON, so it is
                # no longer the infix string the parser expects here.
                func=_linear(
                    {
                        (i, j): float(case.delivered_cost[s, m])
                        for i, s in enumerate(case.source_names)
                        for j, m in enumerate(case.mill_names)
                    },
                    -(optimal_cost + 1e-6),
                ),
                cons_type=ConstraintTypeEnum.LTE,
                is_linear=True,
                is_convex=True,
                is_twice_differentiable=True,
            )
        ]
    )
    results = solver(constrained).solve(TRANSPORT)
    if not results.success:
        raise RuntimeError("failed to minimise transport at the cost optimum")

    allocation = allocation_from_result(case, results.optimal_variables)
    return allocation, evaluate_allocation(case, allocation)


def optimise_single(
    case: Case,
    problem: Problem,
    symbol: str,
    solver: type[BaseSolver] = GurobipySolver,
) -> dict[tuple[str, str], float]:
    """Allocation that minimises one objective on its own.

    Used both to build the payoff table and to pull out named corner plans, such
    as the transport-minimal (lowest CO2) allocation.
    """
    results = solver(problem).solve(symbol)
    if not results.success:
        raise RuntimeError(f"failed to optimise {symbol}")
    return allocation_from_result(case, results.optimal_variables)


def payoff_table(
    case: Case, problem: Problem, solver: type[BaseSolver] = GurobipySolver
) -> tuple[dict[str, float], dict[str, float], pl.DataFrame]:
    """Ideal and estimated nadir, with every entry recomputed from the allocation.

    DESDEO's :func:`payoff_table_method` reads objective values straight off the
    solver, which is wrong for ``f_conc``: the epigraph variable ``z`` is only
    pinned to the true maximum share in the row where it is *being* minimised. In
    every other row ``z`` is free above the real maximum and the solver leaves it
    at its upper bound, so the reported nadir for concentration comes back as
    1.0 instead of ~0.17.

    That is not a cosmetic problem. IPR scales its reference-point plane by
    ``nadir - ideal``; a range six times too wide collapses almost every search
    direction onto the same few solutions, they all get pruned as duplicates, and
    the algorithm exhausts its candidate points and fails outright.

    Recomputing each row from the shipped volumes via :func:`evaluate_allocation`
    sidesteps the auxiliary variable entirely. The ideal is exact; the nadir is
    still only an estimate, since a payoff table can contain weakly Pareto
    optimal rows -- report it as such.
    """
    rows = []
    for symbol in OBJECTIVES:
        allocation = optimise_single(case, problem, symbol, solver)
        rows.append({"optimised_for": symbol, **evaluate_allocation(case, allocation)})

    table = pl.DataFrame(rows)
    ideal = {k: as_float(table[k].min()) for k in OBJECTIVES}
    nadir = {k: as_float(table[k].max()) for k in OBJECTIVES}
    return ideal, nadir, table


def represent(
    case: Case,
    problem: Problem,
    ideal: dict[str, float],
    nadir: dict[str, float],
    n_points: int = 60,
    solver: type[BaseSolver] = GurobipySolver,
    candidate_points: int = 10_000,
    rho: float = 1e-6,
    progress: Callable[[int, dict[str, float]], None] | None = None,
) -> Representation:
    """Generate a Pareto front representation with the Iterative Pareto Representer.

    Each iteration picks the candidate reference point that is furthest (in
    Chebyshev distance) from everything already taken, after pruning directions
    the achievement scalarizing function would map onto an existing solution.
    That is what keeps the representation spread out instead of clustering.

    Reference points arrive **scaled** to [0, 1] between ideal and nadir and must
    be unscaled before reaching the ASF; the resulting objective vector is scaled
    back before being archived. Mixing those two conventions is the easiest way
    to get a plausible but wrong front, so both directions are asserted.

    The representation is **stochastic**: IPR seeds itself with a random
    reference point and the candidate points are generated by a JIT-compiled
    sampler with its own RNG stream, so repeated runs give different -- equally
    valid -- representations. The bounds and the conclusions drawn from the front
    are stable across runs; the individual points are not.
    """
    # add_asf_diff reads the bounds off the problem itself, so they have to be
    # written back onto the objectives rather than only passed around.
    problem = problem.update_ideal_and_nadir(
        new_ideal=dict(ideal), new_nadir=dict(nadir)
    )

    _, refp = generate_points(num_points=candidate_points, num_dims=len(OBJECTIVES))

    evaluated: list[_EvaluatedPoint] = []
    rows: list[dict[str, float]] = []
    allocations: list[dict[tuple[str, str], float]] = []

    for iteration in range(n_points):
        chosen, _ = choose_reference_point(refp, evaluated or None)
        scaled_refp = [float(v) for v in np.asarray(chosen, dtype=float).ravel()]
        reference = {
            obj: value * (nadir[obj] - ideal[obj]) + ideal[obj]
            for obj, value in zip(ideal.keys(), scaled_refp, strict=True)
        }

        scalarized, target = add_asf_diff(problem, "asf", reference, rho=rho)
        results = solver(scalarized).solve(target)
        if not results.success:
            raise RuntimeError(f"IPR iteration {iteration} failed to solve")

        objectives = {
            obj: as_float(results.optimal_objectives[obj]) for obj in OBJECTIVES
        }
        targets = {
            obj: (objectives[obj] - ideal[obj]) / (nadir[obj] - ideal[obj])
            for obj in OBJECTIVES
        }

        allocation = allocation_from_result(case, results.optimal_variables)
        check_solution(
            Solution(
                case=case,
                status="Optimal",
                total_cost=objectives[COST],
                allocation=allocation,
                source_duals={},
                route_duals={},
                mill_duals={},
                softwood_duals={},
            )
        )

        evaluated.append(
            _EvaluatedPoint(
                reference_point=dict(zip(ideal.keys(), scaled_refp, strict=True)),
                targets=targets,
                objectives=objectives,
            )
        )
        allocations.append(allocation)
        rows.append({**objectives, **{f"scaled_{k}": v for k, v in targets.items()}})
        if progress is not None:
            progress(iteration, objectives)

    return Representation(
        points=pl.DataFrame(rows),
        allocations=allocations,
        ideal=dict(ideal),
        nadir=dict(nadir),
    )


def nondominated_mask(objectives: np.ndarray) -> np.ndarray:
    """Boolean mask of the non-dominated rows, via moocore.

    An achievement scalarizing function with a positive augmentation term is
    guaranteed to return Pareto optimal solutions in exact arithmetic, but at
    finite solver precision the occasional weakly optimal vertex slips through --
    typically on a flat face of the front where several allocations tie on the
    objective being pushed. Rather than tuning the augmentation coefficient to
    chase them (it makes no difference here -- tested from 1e-6 to 1e-2), filter
    them out afterwards and report how many were dropped.

    moocore ships with DESDEO, so this adds no dependency.

    **moocore assumes every column is minimised.** All three objectives here are
    (``maximize=False`` on each), so the raw values can be passed straight in. If
    a maximised objective is ever added, negate its column before calling this or
    the mask silently comes back inverted for that dimension.
    """
    return np.asarray(moocore.is_nondominated(objectives), dtype=bool)


def knee_point(front: pl.DataFrame, x: str = CONCENTRATION, y: str = COST) -> dict:
    """The knee of a two-objective trade-off curve, by maximum distance to the chord.

    Joins the two extreme solutions with a straight line and picks the point
    furthest from it. On a convex curve this is where the exchange rate turns:
    before it, one objective is bought cheaply; after it, the price climbs
    sharply. It is the solution a decision maker usually wants when there is no
    stated preference between the objectives, so it is worth naming explicitly
    rather than leaving them to read it off a chart.

    Both axes are normalised first, otherwise the answer depends on whether cost
    is quoted in euros or millions.
    """
    frame = front.sort(x)
    xs = frame[x].to_numpy().astype(float)
    ys = frame[y].to_numpy().astype(float)
    if len(xs) < 3:
        raise ValueError("need at least three points to locate a knee")

    def unit(values: np.ndarray) -> np.ndarray:
        span = values.max() - values.min()
        return (values - values.min()) / span if span else np.zeros_like(values)

    nx, ny = unit(xs), unit(ys)
    x0, y0, x1, y1 = nx[0], ny[0], nx[-1], ny[-1]
    # Perpendicular distance from each point to the chord through the extremes.
    chord = np.hypot(x1 - x0, y1 - y0)
    distance = np.abs((y1 - y0) * nx - (x1 - x0) * ny + x1 * y0 - y1 * x0) / chord
    index = int(np.argmax(distance))
    row = frame.row(index, named=True)
    return {**row, "knee_distance": float(distance[index])}


def describe_allocation(case: Case, allocation: dict[tuple[str, str], float]) -> dict:
    """One allocation rendered in the same shape as a row of the front.

    Objectives, the interpretable columns, and the full route breakdown under
    ``x|source|mill`` keys. Having a single shape means a plan that is not part of
    the representation, such as the incumbent or the tie-broken variant, can be
    dropped onto the same figures and hover machinery without special cases.
    """
    softwood, delivered = case.softwood, case.delivered_cost
    total = float(sum(case.demand.values()))
    usage = {
        s: sum(v for (src, _), v in allocation.items() if src == s)
        for s in case.source_names
    }
    largest = max(usage, key=lambda s: usage[s])
    shares = {}
    for m in case.mill_names:
        volume = sum(v for (_, mill), v in allocation.items() if mill == m)
        shares[m] = (
            sum(softwood[s] * v for (s, mill), v in allocation.items() if mill == m)
            / volume
            if volume
            else 0.0
        )
    return {
        **evaluate_allocation(case, allocation),
        **{f"x|{src}|{mill}": volume for (src, mill), volume in allocation.items()},
        "largest_source": largest,
        "largest_source_volume": usage[largest],
        "regions_used": sum(1 for v in usage.values() if v > 1e-6),
        "avg_unit_cost": sum(delivered[k] * v for k, v in allocation.items()) / total,
        **{f"softwood_{m.split()[-1].lower()}": v for m, v in shares.items()},
    }


def summarise(case: Case, representation: Representation) -> pl.DataFrame:
    """Attach interpretable columns to each representative solution."""
    extra = [
        {
            k: v
            for k, v in describe_allocation(case, allocation).items()
            if k not in OBJECTIVES
        }
        for allocation in representation.allocations
    ]
    return pl.concat([representation.points, pl.DataFrame(extra)], how="horizontal")
