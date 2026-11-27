# Universal correlation manuscript: local reproduction

This folder contains the 120-experiment manuscript, its figure assets, a clean
analysis table, and local scripts for rebuilding the analyses and PDF. The
manuscript source incorporates the final discussion from the *Universal
Correlation Derivation* chat: the initial-shape correlation is the strongest
predictor within the six tested material–diameter groups, whereas the common
Mohr–Coulomb-type fit supplies a two-parameter mechanical interpretation. The
two reconstructed stresses share the same inferred contact area in their
denominator, so the stress plot alone does not establish a failure law.

## Provenance

- `ROH_2026_Ioannidou_Kakosimos_120.pdf` and the initial `.tex` were already
  present in this folder. The former is the 10-page PDF linked in the source
  chat; it is retained as the reference version.
- `ROH_2026_Ioannidou_Kakosimos_120_local.pdf` is the rebuilt 10-page version
  with the additional shared-denominator and transferability qualifications.
- `extract_figures.py` recovers the five original figures from the reference
  PDF. It saves the embedded setup image, four vector Form XObjects, and high
  resolution PNG counterparts. The manuscript uses the PNG counterparts
  because the local MiKTeX driver rejects the recovered standalone Form PDFs.
- `prepare_data.py` reads `../../excels/results_summary_ALL_kk.csv` and writes
  `accepted_experiments_120.csv`. The source has 123 unique experiment IDs and
  six empty rows. The accepted table excludes `exp_f_1_30_1`,
  `exp_f_1_25_3`, and `exp_c_half_5_2` following the investigator decisions in
  the source chat. All three are absent from fitting and plots.
- `reproduce_analysis.py` was reconstructed locally from the manuscript
  equations and the source export. It is **not** an original script from the
  ChatGPT cloud sessions. The *Request Project Folder Path* chat contains a
  Library link to the original manuscript package but no script source in its
  messages. The original ZIP has not been accessible in this local session.

## Run locally

Use Python with `numpy`, `reportlab`, `pypdf`, and `pypdfium2`, plus XeLaTeX
for the manuscript. From this folder:

```text
python prepare_data.py
python reproduce_analysis.py
python extract_figures.py
python build_manuscript.py
```

`reproduce_analysis.py` writes the held-out predictions, fitted coefficients,
reconstructed geometry, model comparison, group summaries, diagnostics, and
250 condition-bootstrap samples to `reproduced/`. It also writes regenerated
initial-geometry, model-comparison, and stress/prediction figures as vector
PDFs. `extract_figures.py` rebuilds the exact source-derived figures used by
the manuscript, including the setup image and schematic. No excluded record
appears in the output plots.

## Numerical check

The reconstructed common crown-plane model agrees with the manuscript to
reported precision: adhesion 7.4824 Pa, friction coefficient 0.20175,
loading-condition-held-out R² 0.583, RMSE 0.886 m/s, and MAE 0.709 m/s.
The four-parameter mechanical, group-mean, and two curvature model scores also
agree to three decimals. Stress-space R² by material, the diameter-transfer
scores, median volume, adhesive shares, and contact-curvature range agree with
the published rounded figures.

Three benchmark scores differ under the reconstructed fitting procedure:

| Model | Manuscript R² | Local R² |
| --- | ---: | ---: |
| Initial shape | 0.656 | 0.651 |
| Retained mass | 0.593 | 0.591 |
| Material-specific adhesion and friction | 0.556 | 0.533 |

The deterministic 250-sample bootstrap also differs from the manuscript's
reported interval because the original random seed and resampling details are
unavailable. The reproduced interval is stored with all samples in
`reproduced/common_bootstrap_250.csv`. The local script therefore verifies
the principal result and provides an auditable reconstruction, but it is not
an exact replacement for the original analysis package. When that ZIP is
available, its scripts should be added here and the benchmark discrepancies
resolved against their original definitions.
