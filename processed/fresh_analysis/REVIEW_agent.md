# Independent review: fresh reanalysis of pile-collapse velocity (28 Nov 2026)

I recomputed every number below in Python from the files in `/home/claude/fresh` and `/mnt/user-data/uploads/wind-tunnel`. No existing files were changed. y = ln U_c.

## 1. CRITICAL: one aborted run sets the scatter and the "noise ceiling"
- exp_f_1_25_3 holds **64 % of the within-cell sum of squares**. Removing it cuts the pooled within-cell sd of ln U_post from **0.200 to 0.123**, and the ICC rises from **0.51 to 0.78**. On U_first_10 (108 runs) the within-cell sd is 0.137 and the ICC 0.74.
- The pipeline's conclusions ("85 % replicate scatter", ICC 0.15, "powders do not separate") therefore do not hold for the cleaned set.
- Leave-one-condition-out (42 folds) RMSE of y:
  - constant: 0.273
  - material: 0.225
  - material + D: 0.188
  - plus ln H/D, ln A/H², ln L/D: 0.159
- Material and D carry real signal. CaO sits +0.39 above biochar in ln U, but √ρ_b scaling predicts only +0.08.
- The QC z-scores were computed with the sd inflated by the aborted run. Recomputed leave-one-out after exclusion, **exp_b_half_5_4 has z = −3.45** and exp_b_half_5_1 has +2.7. The screen should be rerun.

## 2. MAJOR: the latest-3 rule removes only biochar
- **All 12 dropped runs are biochar** (sessions of 18–24 March). They sit on average 0.097 lower in ln U than the kept runs of their cells.
- There is no overall chronological drift: within-cell deviation against repeat number gives Spearman 0.08 (p = 0.38).
- However, biochar_31_5 rises steadily over its 7 repeats (3.80 → 6.09 m/s), and the rule keeps the top three.
- Identical `calib_ts` values (for example repeats 2–5 of biochar_31_10) mean "repeat = chronology" cannot be checked for every cell.
- **Recommendation:** keep all runs, add a cell (or session) random effect, and report latest-3 only as a sensitivity case.

## 3. MAJOR: censoring is mis-sized
- Of the 25 `at_ramp_end` runs, only 7 reached the programmed `max_frequency_hz` (allexp).
  - **4 failed only after a hold at the plateau**: exp_c_1_15_2 (556 s at 48 Hz), exp_c_1_25_1 (68 s), exp_f_1_20_3 (188 s at 40 Hz) and exp_f_1_25_2 (454 s). These are delayed failures, so the ramp threshold is right-censored at U_max.
  - exp_f_1_25_1 and exp_f_1_30_1 failed at the 40 Hz cap, with brackets of 0.79 and 1.58 m/s.
  - exp_c_1_7_2 reached 48 Hz, but its first ≥10 % drop came at 7.80 m/s, below the plateau.
- The other 18 failed below the programmed maximum with 0–8 s holds. In those, recording simply stopped after the collapse, so they are **not censored**.
- The two runs that never reach 10 % (exp_b_half_10_2 at U_max 5.84; exp_f_1_10_7 at 8.66, residual 0.98) were dropped. They are the strongest deposits, so dropping them biases the data low. They are right-censored observations.
- The censored runs cluster in flour-31 and CaO, so censoring is informative.
- **Treatment:** use an interval-censored likelihood (Tobit/AFT). Use [U_pre, U_post] for every event and (U_max, ∞) for the roughly 6 runs at the cap or plateau plus the 2 survivors. Report the fit with and without the hold failures.

## 4. MINOR: velocity definition and frame artefacts
- First ≥10 % drop and largest drop differ in only **6 runs**, for example b_half_7_3 (2.41 vs 4.28 m/s) and f_1_7_3 (4.40 vs 6.71 m/s).
- The first-event definition gives a slightly larger within-cell sd (0.137 vs 0.123). The 10 % threshold against 3.4 % baseline noise is defensible.
- In 4 runs the frame before the event jumps spuriously, by +31 to +53 % of H0. In exp_c_half_15_2 this makes drop_fraction = 1.39.
- `allexp.exclude_frames` is **not applied** in `perframe_master.csv`. Five kept runs still contain flagged frames:
  - in exp_c_half_10_1 the flagged frame is the event frame (U10 4.62 → 4.77 m/s when it is removed);
  - in exp_c_1_30_2 it is the spike frame.
- **Fix:** apply the exclusions and require the drop to persist for 2 frames.

## 5. MAJOR: reconstruction geometry rests on a width that is not a pile property
- **W > D in 87 % of runs** (W > 1.05 D in 68 %, maximum 1.33 D), and W hardly correlates with mass (r = 0.16).
- A thickness measured above the arc cannot extend beyond x = ±R unless powder sits on or under the vertical flank. W is most likely pinned by the pipe silhouette or edge glare.
- So n = r/(1−r) is biased (median 1.14, range 0.57–2.73; n < 1 means a concave, cusped profile), and clipping the arc at πR is a symptom of the problem rather than a fix.
- The code itself checks out: V_rev = πb²Hn/(n+2), A = WHn/(n+1), FWHM = W·0.5^{1/n}, the ridge/ellipse branches and A_f = L_c·H + A·a/b are all correct.
- The caps assume an axial semi-axis a = b, but the axial direction is a straight generatrix. Using a = H/tanθ instead changes **L by a median −17 % (range −33 % to −3 %)**, while A_f moves less than 1 %.
- The density Monte Carlo draws independently per run, but the density error is a systematic per material. It should be drawn once per material per simulation; a material intercept absorbs it anyway.
- Using tapped instead of poured density would shrink V by 22–30 %.
- The provenance of `initial_mass_g` needs stating: it is 0.57–8.5 g against nominal 5–30 g, so it is presumably the retained mass.

## 6. MAJOR: the 3D reconstruction adds no information to the force balance
- S_pile/S_section = 1.008 ± 0.061 (r = 0.99), and A_f ≈ V·H/A to within 0.5 % (median). The length cancels.
- Within material × D cells, the slopes of y are:
  - **ln L/D: −0.05 ± 0.08** (not significant)
  - ln M_weighed: −0.08 ± 0.06
  - **ln H/D: −0.35 ± 0.08**
  - **ln A/H²: +0.43 ± 0.06**
- The per-unit-length section groups carry the run-level signal. Keep the 3D reconstruction only as an end-effect sensitivity check.

## 7. MAJOR: dimensional analysis
- **Group count:** μ_w and θ are dimensionless, yet they are listed among the 17 "variables". Correctly, 15 dimensional variables − 3 dimensions = 12 groups, plus μ_w, θ, Tu, RH and HR. HR is missing from the Π table.
- **Missing variables:**
  - **probe height z_p** as z_p/H: the reference velocity is measured inside the pile height, so pile blockage contaminates it and this correlates with H/D;
  - blockage D/B (4.2 % / 6.2 %);
  - apex offset and asymmetry (`asymmetry_fixed_center` exists);
  - windward vs leeward angle (`angle_left/right`);
  - roughness k_s/d, PSD span, powder moisture content, hold time.
- **Bo_SL** uses ρ_b, but the grain Bond number needs ρ_p. That is a factor of 4.9 / 9.1 / 2.8 (biochar / CaO / flour).
- **Endogenous groups** contain U_c and must not be predictors: Re_D, Re_p, Γ_ramp, Γ_g (dU/dt is taken over the 60 s before the event) and S. Γ ≤ 7×10⁻⁵, so it can be dropped. The Re_D minimum is 3.2×10³, not 4×10³.
- The identifiability statement (at most 2 material degrees of freedom) is correct. Note also that D has only two levels and is confounded with blockage and with z_p/H.
- The response Fr* = U/√(g′D) imposes U ∝ √(ρ_b D), but the data contradict this (CaO, §1). Leave those exponents free.

## 8. Recommendations for the correlation fit
1. **Response:** ln U_c (first event), interval-censored as in §3, with exp_f_1_25_3 excluded and the frame exclusions applied.
2. **Predictors:** ln(H/D) and ln(A/H²), or ln S_section with a free exponent; material as 2 degrees of freedom, or one material group chosen a priori (for example ln Bo_p with ρ_p); ln D. Exclude endogenous groups.
3. **Model:** mixed model with a cell random effect. Nest any hill-climb inside the CV; a 0.5 % acceptance rule on 108 runs overfits.
4. **Validation:** leave-one-condition-out (42 folds) as the primary score. Add leave-one-D-out and leave-one-material-out to show what does not extrapolate.
5. **Noise ceiling:** the within-cell sd of 0.137 bounds any condition-level model. Run-level geometry can go below it (0.159 already reaches the cell-mean oracle's 0.176), and that should be stated.
6. **Sensitivity:** all runs vs latest-3; censored likelihood vs dropping censored runs; with and without the 4 hold failures.
