# Correlation exploration (fresh analysis, 28 Nov 2026)

Data: 108 runs (110 latest-≤3 runs minus 2 without a ≥10 % drop). Response U_c = first ≥10 % drop.
Validation: leave-one-condition-out (42 conditions); score R² on ln U, RMSE (m/s), share within ±20 %.
Noise ceiling: repeat SD of ln U = 0.137 against total 0.269 → attainable R² ≈ 0.74.
Search: 5 response groups × {with/without material constant} × all 0–2-term subsets of
{H/D, L/D, A/D², A/H², L/W, A_f/A_c, M*, tan θ, d/D} = 230 models (`correlation_search.csv`).

## Main results

| model | terms | LOCO R² | ±20 % |
|---|---|---|---|
| Fr_D = C_m (baseline) | 3 | 0.518 | 74 % |
| S_c = ρ_aU²A_f/(Mg) = C_m | 3 | 0.561 | 74 % |
| **S_c = C_m (H/D)^−0.75** | 4 | **0.644** | **82 %** |
| Fr_D = C_m (A/H²)^0.35 | 4 | 0.641 | 80 % |
| Universal Fr* = 0.149 (A/H²)^0.22 (d/D)^−0.20 | 3 | 0.553 | 80 % |
| Universal S_c = const | 1 | 0.348 | 61 % |
| Coulomb ½ρ_aU² = (μ_w/C_D)_m Mg/A_f + (c/C_D) A_c/A_f | 4 | 0.611 | 82 % |

Fitted constants: S_c model C_m = 0.30 / 0.61 / 0.33 (biochar / CaO / flour). Coulomb model
μ_w/C_D = 0.11 / 0.33 / 0.17 and c/C_D = 1.6 Pa (common).

## Findings
1. The pile Shields number S = ρ_aU²A_f/(Mg), which uses the reconstructed frontal area and weighed mass, is
   the best single physical group: it outperforms Fr_D both universally (0.35 vs 0.18) and with a material
   constant (0.56 vs 0.52).
2. Adding one shape term reaches 0.64, i.e. 87 % of the noise ceiling; a second term adds ≤0.001.
   H/D, A/H² and A/D² are nearly interchangeable (the shape information is one degree of freedom).
3. Material dependence: with three powders, d/D, ρ_b/ρ_a, φ, Bo_p and HR are aliases of the material
   constant. The universal form with d/D (0.553) carries the powder effect through d/D at 0.09 below the
   material-constant form; it is preferred only if a single closed expression is wanted.
4. Common cohesion does not identify a universal law; material-specific μ_w/C_D is needed (CaO ≈ 3× biochar).
5. Robust to response and censoring: U_post instead of first-10 % changes LOCO R² by ≤0.03; dropping the 25
   ramp-end runs lowers it by ≤0.03.

## Sensitivity after review (REVIEW_agent.md)
Censored (Tobit) fit of S_c = C_m (H/D)^b on all 110 runs, right-censored at U_max for the 2 runs without a
≥10 % drop and the 4 that failed only after holding at the plateau: b = −0.79 (−0.77 uncensored),
C_m = 0.30 / 0.60 / 0.34, σ(ln U) = 0.159, LOCO R² 0.63, 79 % within ±20 %. Censoring does not change the result.
Per-section and whole-pile drag-to-weight numbers agree (ratio 1.01 ± 0.06), so the per-unit-length section
form ρ_aU²H/(ρ_b g A) can replace the 3D-based S without loss.
