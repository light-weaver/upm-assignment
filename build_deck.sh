#!/usr/bin/env sh
# Render the management deck to a beamer PDF.
#
#   ./build_deck.sh
#
# Requires pandoc and pdflatex. Run these first, so outputs/slides/ exists:
#   uv run python run_analysis.py
#   uv run python run_multiobjective.py
#   uv run python make_slide_figures.py
set -eu

cd "$(dirname "$0")"
BUILD=.build-deck
rm -rf "$BUILD"
mkdir -p "$BUILD"

echo "== checking deck numbers against outputs/"
uv run python check_deck.py

echo "== beamer PDF"
# Rendered via .tex rather than straight to PDF so the LaTeX log can be inspected.
# Beamer does not error when a frame overflows -- it silently pushes content off
# the bottom of the slide -- but it does log an overfull \vbox, which is the only
# reliable way to catch it without reading every slide by eye.
#
# metropolis is designed for xelatex/lualatex (it wants Fira Sans). Neither has a
# working font setup here, so this compiles with pdflatex against the default font.
pandoc deck/DECK.md \
  --from markdown-implicit_figures \
  --output "$BUILD/DECK.tex" \
  --to beamer \
  --standalone \
  --include-in-header=deck/beamer-header.tex \
  --resource-path=. \
  --slide-level=2 \
  -V theme=moloch \
  -V aspectratio=169 \
  -V fontsize=10pt \
  -V colorlinks=true

for _ in 1 2; do
  pdflatex -interaction=nonstopmode -halt-on-error \
    -output-directory="$BUILD" "$BUILD/DECK.tex" >/dev/null 2>&1 ||
    { echo "   pdflatex failed:"; tail -25 "$BUILD/DECK.log"; exit 1; }
done
cp "$BUILD/DECK.pdf" DECK.pdf

# metropolis' own title block reports an overfull that clips nothing, so the gate
# covers the content frames only. Every other overfull means text has been pushed
# off the bottom of a slide.
titleline=$(grep -n '\\frame{\\titlepage}' "$BUILD/DECK.tex" | cut -d: -f1)
overfull=$(grep 'Overfull \\vbox' "$BUILD/DECK.log" |
  grep -v "detected at line ${titleline}\b" || true)
if [ -n "$overfull" ]; then
  echo "   FAIL: content pushed off the bottom of a slide:"
  echo "$overfull" | sed 's/^/     /'
  exit 1
fi

pages=$(pdfinfo DECK.pdf 2>/dev/null | awk '/^Pages:/ {print $2}')
echo "   DECK.pdf: ${pages:-?} pages, no frame overflows"

rm -rf "$BUILD"
