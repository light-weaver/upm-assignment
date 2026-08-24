#!/usr/bin/env sh
# Render SUMMARY.md to a 2-page A4 PDF (the format the brief asks to submit).
#
#   ./build_pdf.sh
#
# Requires pandoc and pdflatex. Run run_analysis.py first so outputs/ exists --
# the summary embeds figures from there.
#
# -f markdown-implicit_figures suppresses pandoc's auto-generated figure
# captions, which would otherwise repeat the titles already drawn inside each
# chart -- and cost enough vertical space to push the document onto a third page.
set -eu

cd "$(dirname "$0")"

pandoc SUMMARY.md \
  --from markdown-implicit_figures \
  --output SUMMARY.pdf \
  --pdf-engine=pdflatex \
  --include-in-header=pandoc/header.tex \
  --resource-path=. \
  -V papersize=a4 \
  -V geometry:margin=1.8cm \
  -V fontsize=10pt

pages=$(pdfinfo SUMMARY.pdf 2>/dev/null | awk '/^Pages:/ {print $2}')
echo "Wrote SUMMARY.pdf (${pages:-?} pages)"
[ "${pages:-0}" -le 2 ] || echo "WARNING: over the brief's 2-page limit"
