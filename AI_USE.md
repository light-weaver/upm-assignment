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
- **Drafting the slide deck and `README.md`**, which I then edited for emphasis and framing.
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



## Assessment

The assistant was substantially faster than I would have been at boilerplate — data loading,
matplotlib, table plumbing — and useful as a check on the LP formulation. The analytical content
that matters (what to model, what to test, what the answer means) was mine, and every number in
the deck is reproducible from `run_analysis.py`. I can explain and defend all of it.
