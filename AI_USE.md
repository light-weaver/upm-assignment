# Use of generative AI

The brief permits AI use and asks for a note describing it. I used **Claude Code** (Anthropic's
CLI coding agent) throughout, in an interactive session where I directed the work and reviewed
each step.

## What it was used for

- **Reading the inputs.** Extracting the brief from the `.docx` and the three sheets from the
  `.xlsx` so I could see the data without opening Office.
- **Writing the code.** The package in `src/upm_assignment/`, the driver, and the figures were
  drafted by the assistant against my instructions on structure and approach: a `Case` dataclass
  with scenarios derived at the data layer rather than by mutating the model, an independent
  `check_solution()` rather than trusting the solver's status, and finite-difference verification
  of the shadow prices.
- **Chart implementation.** Palette selection and matplotlib code, against a colour-vision-safety
  validator.
- **Drafting `SUMMARY.md`, `MULTIOBJECTIVE.md`, the slide deck and `README.md`**, which I then
  edited for emphasis and framing.
- **Build tooling.** Rendering the deck to a beamer PDF, and the checks around it: that the numbers
  quoted on the slides still match the generated outputs, and that no slide overflows its frame.

## What I decided rather than delegated

- The **formulation**: an LP, why the ratio constraint linearises, and that fixed mill demand
  makes it exactly equivalent to an absolute softwood floor.
- Which **sensitivities were worth running** — in particular the Kainuu availability sweep rather
  than a single downside point, which is what exposed that the cost curve is flat above 210 and
  that route capacity, not availability, is the real constraint.
- The **interpretation and the recommendation**, including the judgement that the Kainuu downside
  is immaterial and that route capacity is the first thing to investigate.

## What I verified independently

I did not take the model's or the solver's word for the results:

- The workbook's pre-computed delivered unit cost is re-derived from procurement + transport for
  all 24 routes (`validate()`), rather than assumed correct.
- The final allocation is re-checked against all four constraint families and the objective
  recomputed from scratch, outside the solver (`check_solution()`).
- All 35 shadow prices are re-derived by re-solving with perturbed inputs and compared to the
  reported duals (`verify_marginals()`). This caught a real problem: my first version only
  checked region availability, which does not bind in this instance, so it was comparing zero
  against zero and proving nothing. It now covers route capacity and the quality floors too.
- The maximum feasible softwood floors quoted in §3 were found by bisection, not read off a chart.
- Two apparent "errors" during development turned out to be CBC's own solve tolerance (a volume
  3×10⁻⁶ over a bound, and a finite difference differing in the sixth decimal). I confirmed the
  cause rather than loosening the checks blindly; tolerances are now scaled to the magnitude being
  compared, and the reasoning is recorded in the docstrings.
- The type checker initially reported "0 errors" because it was silently not checking the source
  tree. I confirmed this by feeding it a file with deliberate type errors, which it also passed.
  After configuring it properly it found four real unnarrowed-null issues, now fixed.
- Beamer silently overflows a slide rather than erroring, so text simply vanishes off the bottom.
  Reading the rendered slides caught four of these. Automating the check against the LaTeX log
  then found nine, including several I had looked at and passed. The build now fails on any
  overfull frame.
- One of those overflows resisted every edit to the text and the figure, always by exactly
  11.89pt. The cause was the `\bigskip` that pandoc's `longtable` output adds above and below
  every table, which is fixed and independent of content.
- Numbers taken from the Pareto front drift between runs, since the representation is a stochastic
  sample. The deck and the report now quote the stable anchors, and round the knee.

## Assessment

The assistant was substantially faster than I would have been at boilerplate — data loading,
matplotlib, table plumbing — and useful as a check on the LP formulation. The analytical content
that matters (what to model, what to test, what the answer means) was mine, and every number in
the summary is reproducible from `run_analysis.py`. I can explain and defend all of it.
