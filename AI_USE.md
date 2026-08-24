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
- **Drafting the problem formulation.** The LLM suggested a problem formulation which I linearlized. After the initial LP experiments, I asked it to solve a three-objective version of the problem, based on the formulation I gave to it. I also gave it access to DESDEO, which I am the developer of.
- **Writing the code.** The code was implemented based on the problem formulation, and    included some sanity checks. I went over the code to make sure it was doing what I wanted. It looked fine, saved me quite a bit of typing. Though there were a few bugs I had to fix for it. If I had not intervened, it seemed perfectly happy to generate thousands of lines of code to apply fixes that it hallucinated.
- **Figure implementation.** Usually I'd do this myself but I decided to bang my head against the LLM to see what it could do. Getting this to a satisfactory state took longer than actually solving the problem.
- **Drafting the slide deck and this document.** Decided to use Claude for this as well. I have never used an LLM to write a slide deck before, nor have I used beamer or reveal.js. The was the longest step of this exercise and probably a waste of time. I basically rewrote both this document and the slide deck. It also didn't help that whenever I wanted the LLM to make a small change, it would do quite verbose edits of quite a lot of files. Very inefficient way to do things. But I suppose the LLM gave me a starting point to work from.
