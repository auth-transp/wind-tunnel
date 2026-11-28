# Hill-climb correlation for the collapse condition, event-based critical velocity

**Data:** 123 runs, 42 condition cells (1–7 repeats, median 3), three powders (wheat flour,
biochar, CaO), pipe OD 21 and 31 mm. No run excluded — the event definition
U_c = U_post (wind speed at the single largest frame-to-frame height drop) is valid for all 123.
**Script:** [hill_climb_collapse.py]({{!artifact:619bf3f1-7c67-41ba-8c53-7ee2197d8062}}), seed 20260127,
grouped CV = 5 repeats × 7 folds drawn over the 42 cells.

---

## 1. Headline

The condition does not determine the collapse velocity. Of the variance of ln Fr_c,
**85 % is replicate scatter within a single condition cell** (ICC = 0.146). A correlation built on
material, diameter and loading alone can therefore only ever address the remaining 15 %, and the
oracle test confirms it: predicting each run from the mean of its own replicates gives RMSE
0.1630 (in-sample cell means) / 0.2009 (df-corrected within-cell sd) against a constant-only
CV RMSE of 0.2188.

What the hill climb does recover is not a condition-level law but a **run-level shape effect**:
the deposit's own measured cross-section, A₀/H₀², carries the signal, and it varies between
replicates of the same condition. That is why the converged model reaches CV RMSE 0.1992, i.e.
sits at the df-corrected replicate-scatter floor (fraction of attainable improvement 1.10 against
the df-corrected oracle, 0.35 against the naive cell-mean oracle). The model is not beating
physics — it is using a run-level measurement the condition-level oracle is not allowed to see.

The practically important result is a different one: **on the event response the correlation no
longer depends on deleting two runs.** With the old pipeline response, deleting exp_f_1_30_1 and
exp_f_1_25_3 moved the converged-model CV RMSE from 0.3707 to 0.1515 (−59 %); with the event
response the same deletion moves it from 0.1992 to 0.1540 (−23 %) and leaves the selected form
unchanged. The fragility reported earlier is a property of the old response, not of the experiment.

---

## 2. Converged correlation

Hill climb over 13 eligible groups plus a per-material-intercept move, ADD/DROP, accept at
> 0.5 % CV RMSE reduction:

**Fr_c = U_c / √(g′D) = 0.193 · (A₀/H₀²)^0.330 · ((dU/dt)_c/g′)^−0.0847**

with g′ = (ρ_b − ρ_a)/ρ_a · g. In log form,
ln Fr_c = −1.6459 + 0.3299 ln(A₀/H₀²) − 0.0847 ln((dU/dt)_c/g′).

- in-sample R² = 0.197; CV RMSE 0.1992 → prediction factor ×/÷ 1.22
- **no material intercept was selected, and no density, cohesion or d₅₀ group entered.** Once the
  deposit's measured shape is in the model, the three powders do not separate.

| term | estimate | bootstrap 2.5 % | bootstrap 97.5 % | bootstrap sd |
|---|---|---|---|---|
| ln C (constant) | −1.6459 | −2.5351 | −0.7670 | 0.4197 |
| ln(A₀/H₀²) | +0.3299 | +0.2498 | +0.4347 | 0.0463 |
| ln((dU/dt)_c/g′) | −0.0847 | −0.1578 | −0.0161 | 0.0339 |

C = 0.193 (95 % CI 0.079–0.464). Cluster bootstrap, 2000 resamples of the 42 condition cells;
all 2000 resamples were full rank and used.

### Trajectory

| step | move | CV RMSE | step gain | gain vs constant |
|---|---|---|---|---|
| 0 | constant only | 0.2188 | — | — |
| 1 | ADD A₀/H₀² | 0.2046 | 6.50 % | 6.50 % |
| 2 | ADD (dU/dt)_c/g′ | 0.1992 | 2.66 % | 8.99 % |

No further ADD or DROP (including the per-material-intercept move) cleared the 0.5 % threshold.
The measured-geometry-only model, A₀/H₀² alone, gives CV RMSE 0.2046 (6.5 % gain) and is the
variant to prefer if the ramp term is judged too close to the event.

---

## 3. Response and length scale

Fr_c = U_c/√(g′L), sd of the log response (smaller = tighter collapse). D is the tightest and is
used throughout.

| L | sd ln Fr (event) | sd ln Fr (old pipeline) |
|---|---|---|
| **D** | **0.2171** | 0.3722 |
| FWHM₀ | 0.2267 | 0.3753 |
| √A₀ | 0.2327 | 0.3766 |
| H₀ | 0.2678 | 0.3961 |

Note that in a log-linear model with free exponents the choice of length scale is inside the
model span (ln Fr_H = ln Fr_D − ½ ln(H₀/D)); it changes the constant-only baseline, not the
attainable fit.

---

## 4. Oracle ceiling

Each run predicted by the mean of its own replicates, all quantities as standard deviations of
ln Fr_c (like-for-like with the CV RMSE).

| quantity | value |
|---|---|
| total sd, ln Fr_c | 0.2171 |
| replicate (within-cell) sd | 0.2009 |
| between-cell sd | 0.0831 |
| ICC(1) | 0.146 |
| oracle RMSE, naive cell means (in-sample) | 0.1630 |
| oracle RMSE, df-corrected | 0.2009 |
| constant-only CV RMSE | 0.2188 |
| converged model CV RMSE | 0.1992 |
| fraction of attainable improvement reached (df-corrected oracle) | 1.10 |
| fraction of attainable improvement reached (naive oracle) | 0.35 |

Read plainly: the attainable band between a constant and a perfect condition-level predictor is
0.2188 → 0.2009 in honest (df-corrected) terms, i.e. **0.018 in RMSE units, 8 % of the response
sd**. There is almost nothing at the condition level to correlate. Any report of a strong
condition-level correlation on these data would be an artefact.

---

## 5. Required comparisons

CV RMSE of the log response; "constant" is the intercept-only model of the same type (with the
same material-intercept setting) on the same rows and folds.

| model | response | n | CV RMSE | constant | gain |
|---|---|---|---|---|---|
| converged (A₀/H₀² + ramp) | event | 123 | 0.1992 | 0.2188 | 9.0 % |
| converged | event | 121 | 0.1540 | 0.1805 | 14.7 % |
| converged | old | 123 | 0.3707 | 0.3737 | 0.8 % |
| converged | old | 121 | 0.1515 | 0.1662 | 8.8 % |
| A₀/H₀² only | event | 123 | 0.2046 | 0.2188 | 6.5 % |
| A₀/H₀² only | event | 121 | 0.1634 | 0.1805 | 9.5 % |
| A₀/H₀² only | old | 123 | 0.3695 | 0.3737 | 1.1 % |
| A₀/H₀² only | old | 121 | 0.1535 | 0.1662 | 7.7 % |
| material + A₀/H₀² + d₅₀/D | event | 123 | 0.1992 | 0.2227 | 10.6 % |
| material + A₀/H₀² + d₅₀/D | event | 121 | 0.1597 | 0.1857 | 14.0 % |
| material + A₀/H₀² + d₅₀/D | old | 123 | 0.3677 | 0.3760 | 2.2 % |
| material + A₀/H₀² + d₅₀/D | old | 121 | 0.1553 | 0.1721 | 9.8 % |

**Sanity check.** The brief's reference figures for material + A₀/H₀² + d₅₀/D are reproduced:
old/121 → 0.1553 against 0.1542 (+0.7 %); old/123 → 0.3677 against 0.3632 (+1.2 %);
event/123 → 0.1992 against 0.2016 (−1.2 %); event/121 → 0.1597 against 0.1675 (−4.7 %). The
required 0.1542 figure is matched to within 0.7 %. The event/121 figure differs by 4.7 %, which is
within fold-draw variation for a 121-run grouped CV but is the largest discrepancy of the four.

---

## 6. Negative controls

- **Residual vs ramp end point U_max (Spearman).** Converged model on the event response:
  ρ = +0.392 (p = 7.3 × 10⁻⁶). Same model on the old response: ρ = +0.514 (p = 1.2 × 10⁻⁹).
  Raw response vs U_max: +0.525 (event), +0.522 (old). The event residual sits at the
  0.39–0.40 level quoted for activity-based onsets, i.e. the confound is reduced relative to the
  old response but not removed. Part of it is mechanical: a run that collapses late must have a
  high U_max, since U_max ≥ U_c by construction.
- **Ramp group conditional on the event.** (dU/dt)_c is evaluated at the collapse frame, so it is
  conditional on when the collapse happened. Spearman((dU/dt)_c, U_c) = −0.208 (p = 0.021) —
  weak, so it is not a disguised copy of the response, but it is not a pre-collapse quantity
  either.
- **Endogenous groups excluded.** Re_D = U_c D/ν and γ/(ρ_a U_c² d₅₀) contain the response.
  Regressing ln Fr_c on ln Re_D alone gives CV RMSE 0.1869 — better than the converged model,
  by self-prediction. Both are written to the dataset and marked ENDOGENOUS, and both were kept
  out of the hill-climb moves.

## 7. Weighted sensitivity

Refit with w = 1/max(velocity_uncertainty_ms, 0.0144 m/s); the floor is the 5th percentile of the
positive values and is needed because 17 runs have a zero velocity step (U_pre = U_post). **The
converged form does not change**: A₀/H₀² + (dU/dt)_c/g′, no material intercept, CV RMSE 0.1979
against a weighted constant of 0.2212 (10.5 % gain). Coefficients +0.3187 and −0.0776, both inside
the unweighted bootstrap intervals.

---

## 8. Provenance of every group

| group | formula | provenance | in hill climb |
|---|---|---|---|
| H₀/D | H0 / D | MEASURED | yes |
| A₀/D² | A0 / D² | MEASURED | yes |
| A₀/H₀² | A0 / H0² | MEASURED | yes |
| FWHM₀/D | FWHM0 / D | MEASURED | yes |
| H₀/FWHM₀ | H0 / FWHM0 | MEASURED | yes |
| A₀/(H₀·FWHM₀) | shape factor | MEASURED | yes |
| d₅₀/D | d50 / D | MEASURED (laser diffraction) | yes |
| d₅₀/H₀ | d50 / H0 | MEASURED | yes |
| d₅₀/FWHM₀ | d50 / FWHM0 | MEASURED | yes |
| Γ_ramp | (dU/dt)_collapse / g′ | MEASURED (anemometry; evaluated at the collapse frame) | yes |
| ρ_b/ρ_a | ρ_b / ρ_a | MODEL-DERIVED — literature bulk density | yes |
| Coh_SL | γ/(ρ_a g d₅₀²) | MODEL-DERIVED — literature γ = 3×10⁻⁴ kg/s² | yes |
| M* | m_nominal/(ρ_b D³) | MODEL-DERIVED — nominal charge + literature bulk density | yes |
| Re_D | U_c D/ν | measured inputs, **ENDOGENOUS** | no |
| Coh_U | γ/(ρ_a U_c² d₅₀) | model-derived, **ENDOGENOUS** | no |

The response itself is part model-derived: Fr_c uses g′, which contains the literature bulk
density. The ratio U_c/√D is fully measured; only the density factor is selected from literature.
**The converged model contains only MEASURED groups** — no literature density or cohesion value
enters the correlation other than through g′ in the response.

Several groups are exactly collinear in logs (e.g. ln(d₅₀/H₀) = ln(d₅₀/D) − ln(H₀/D); the four
geometric ratios span only three dimensions). The hill climb rejects any move that makes the
design rank-deficient, so a composite never enters as an independent gain.

---

## 9. Figure

![Hill-climb trajectory and parity]({{!artifact:685031ee-422e-44a5-8160-bc90dcf114e9}})

**(a)** Grouped CV RMSE of ln Fr_c after each accepted move; the dashed line is the df-corrected
replicate-scatter floor (0.2009), the RMSE a perfect condition-level predictor would still leave.
**(b)** Observed against predicted Fr_c for the converged model, all 123 runs; open circles 21 mm
pipe, filled squares 31 mm, grey line 1:1. The two runs the old pipeline treated as outliers are
named: exp_f_1_30_1 is an ordinary run on the event definition (U_c = 6.98 m/s), and
exp_f_1_25_3 (U_c = 1.56 m/s) is the single genuine low-velocity collapse.

---

## 10. Verdict

A usable correlation exists, but it is weak and it is a shape correlation, not a
material-and-diameter law. State it as: the critical Froude number rises with the deposit's
measured flatness, Fr_c ∝ (A₀/H₀²)^0.33, with a factor-1.22 prediction band and no significant
material separation. Do not state it as a general condition-level correlation — at ICC 0.146,
85 % of the run-to-run variation is not explainable from the condition at all. Settling that would
require more repeats per cell (currently 1–7, median 3), not more groups.
