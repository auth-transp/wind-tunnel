"""Build the self-contained manuscript with XeLaTeX."""

import subprocess
from pathlib import Path

from pypdf import PdfReader


ROOT = Path(__file__).resolve().parent
SOURCE = "ROH_2026_Ioannidou_Kakosimos_120.tex"
JOB = "ROH_2026_Ioannidou_Kakosimos_120_local"


def main() -> None:
    for pass_number in (1, 2, 3):
        result = subprocess.run(
            ["xelatex", "-interaction=nonstopmode", "-halt-on-error",
             f"-jobname={JOB}", SOURCE],
            cwd=ROOT, capture_output=True, text=True, errors="replace",
        )
        if result.returncode:
            print(result.stdout[-5000:])
            print(result.stderr[-2000:])
            raise SystemExit(f"XeLaTeX pass {pass_number} failed")
    pdf = ROOT / f"{JOB}.pdf"
    pages = len(PdfReader(pdf).pages)
    if pages != 10:
        raise SystemExit(f"Expected 10 A4 pages, obtained {pages}")
    log = (ROOT / f"{JOB}.log").read_text(encoding="utf-8", errors="replace")
    if any(phrase in log.lower() for phrase in
           ("undefined references", "undefined citations", "labels may have changed")):
        raise SystemExit("Unresolved references or citations remain")
    print(f"Built {pdf.name}: {pages} pages, references resolved")


if __name__ == "__main__":
    main()
