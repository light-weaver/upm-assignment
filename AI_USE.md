# Use of generative AI

I used **Claude Code** (Anthropic's
CLI coding agent) throughout, in an interactive session where I directed the work and reviewed
each step. This includes generating the initial drafts for the code, figures, slide deck,
as well as this document. The code was manually checked for errors, the figures were
modified manually for style and clarity, and the language for the slide deck and this document
was basically rewritten because I did not like how the LLM wrote it.

## What it was used for

- **Reading the inputs.** Extracting the brief from the `.docx` and the three sheets from the
  `.xlsx` so I could see the data without opening Office. I double checked the parsing, seemed fine.
- **Drafting the problem formulation.** The LLM suggested a problem formulation which I linearlized.
- **Writing the code.** The code was implemented based on the problem formulation, and    included some sanity checks. I went over the code to make sure it was doing what I wanted. It looked fine, saved me quite a bit of typing.
- **Figure implementation.** Usually I'd do this myself but I decided to bang my head against the LLM to see what it could do. Getting this to a satisfactory state took longer than actually solving the problem.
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
