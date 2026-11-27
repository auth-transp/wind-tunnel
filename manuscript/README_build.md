# ROH 2026 manuscript - build instructions

## Files
manuscript.tex        LaTeX source (English body, Greek title and abstract after the references)
fig1_setup.png        experimental arrangement, visualisation and image processing
fig2_geometry.png     initial pile geometry (height against width, height against charge)
fig3_velocity.png     reported critical velocity by material, diameter and deposited mass
fig4_criterion.png    crown-plane criterion: stress plane, held-out parity, adhesion profile
fig5_froude.png       observed against predicted densimetric Froude number
dimensionless_dataset_cld.csv     the runs with all dimensionless groups and the exclusion flag
forces_bulk_density_corrected.csv recomputed forces on the bulk-density basis
hillclimb_summary.csv / correlation_coefficients.csv  search table and fitted constants

Superseded and no longer referenced: fig3_cessation.png, fig4_forcebalance.png, fig5_parity.png.

Keep all files in one directory.

## Compiling
Use XeLaTeX, twice:

    xelatex manuscript.tex
    xelatex manuscript.tex

XeLaTeX is required for two reasons: it loads Times New Roman directly from the Windows font
set, which is what the template specifies, and it typesets the Greek abstract from Unicode
without an LGR font substitution. pdfLaTeX will not compile this file as written. If only
pdfLaTeX is available, replace the fontspec and polyglossia block with

    \usepackage[utf8]{inputenc}
    \usepackage[LGR,T1]{fontenc}
    \usepackage[greek,english]{babel}
    \usepackage{mathptmx}

and wrap the Greek section in \selectlanguage{greek} instead of the greek environment. The
Greek text will then be set in a Computer Modern Greek face rather than in Times.

## Template compliance
A4 with 25 mm margins on all sides, no page numbers, Times New Roman 11 pt, single spacing,
a blank line between paragraphs with no indentation, five blank lines at the top of page one,
three heading levels (12 pt bold capitals, 11 pt bold, 11 pt italic), figure captions at 11 pt,
name-year citations, and the second-language title and abstract placed after the references.

## Length
The compiled length was not verified, because no TeX distribution is available in the analysis
environment. The estimate below is arithmetic on the measured body word count (3,026 words from
the Introduction to the references, excluding figures, tables and displayed equations) and on the
actual aspect ratio of each figure file at its \includegraphics width, with a text block of
160 x 247 mm and 650 words per page.

    title block and five blank lines   0.25
    abstract and keywords              0.34
    body text (3,026 words)            4.66
    five figures with captions         1.59
    two tables                         0.28
    four equations                     0.14
    references (424 words, \small)   0.47
    Greek page (follows \clearpage)    1.00
    total                              8.73 of 10 pages

Five figures and two tables are included. Three files from earlier versions are no longer
referenced and can be deleted from this folder: fig3_cessation.png, fig4_forcebalance.png and
fig5_parity.png. Check the page count on the first compilation; if it overruns, Section 3.4 is
the longest and the first place to shorten.

## Model
Primary: a Coulomb-type interface criterion written per unit pipe length, so the unmeasured axial
extent does not enter the velocity equation. Fitted coefficients mu_w = 0.303 (wall-friction angle
16.9 deg) and c_w = 1.5 Pa; held-out R2 0.523, RMSE 0.965 m/s. The adhesion term is not
identifiable: suppressing it costs 1.1 per cent and a one-parameter friction law scores 0.527.
Secondary: the same balance in dimensionless form, Fr_c = C_m (S0/H0^2)^0.345 (d50/D)^0.225 with
C_m = 2.43, 3.25, 2.27 for biochar, CaO and flour; held-out R2 0.579 in velocity units.
All results use bulk densities (Table 1); the particle-density values are mentioned once in
Section 2.2 and are not used.

## Analysis basis
Two runs are excluded by a stated rule, a recorded cessation velocity below 2 m/s
(exp_f_1_30_1 at 0.21 m/s and exp_f_1_25_3 at 1.56 m/s, both flour on the 31 mm pipe), leaving
121 of the 123 runs that carry data. Both are flagged rather than deleted in the two CSV files.
The correlation is sensitive to this choice and Section 3.4 reports the sensitivity.

## Items to complete before submission
The affiliation line carries a department and postal address that should be confirmed. Panels A
and B of Figure 1 retain Greek labels from the original record of the installation and would
need relabelling for an English body. The acknowledgement names the Transport Phenomena
Laboratory and should be checked against the funding and facility statements required.
