#!/bin/sh
# Rebuild the PDF. Needs Chrome or Chromium; or open writeup.html and print it to PDF (A4, no headers).
cd "$(dirname "$0")" && "${CHROME:-google-chrome}" --headless --no-sandbox --no-pdf-header-footer --print-to-pdf=writeup.pdf writeup.html
