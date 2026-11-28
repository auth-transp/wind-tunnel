# Measured bulk densities: what the tapping campaign changes

`excels/tapping_.xlsx` supplies the measurement the manuscript's own conclusions asked for,
poured and tapped bulk density per batch. It replaces the three literature-selected values
every force in this study has rested on. Reproduced by
`wind-tunnel/scripts/analyse_tapping_density.py`; tables in `processed/tapping/`.

## 1. The measurement

The deposit is funnel-poured onto the pipe crown and never tapped, so the quantity that
applies to it is the aerated (poured) density, not the tapped one.

| powder | measured rho_A (kg/m3) | n | assumed | ratio |
|---|---|---|---|---|
| wheat flour | 519.4 +/- 25.4 | 17 | 510 | 1.018 |
| biochar | 315.9 +/- 61.8 | 10 | 300 | 1.053 |
| CaO | 368.4 +/- 45.3 | 9 | 600 | **0.614** |

Two of the three literature selections were close, within 6 per cent. **CaO was
over-estimated by 39 per cent.** The spread between charges is far larger than the volume
reading resolution, so it records genuine packing variability rather than measurement error,
and it is largest for biochar at 20 per cent of the mean.

## 2. Two caveats on the tapped quantities

Tapped density rho_T is 452.8 (biochar), 471.9 (CaO) and 738.1 (flour) kg/m3, giving Hausner
ratios of 1.44, 1.29 and 1.42 and Carr indices of 29.6, 22.0 and 28.9 per cent. Neither
quantity should be used for cross-material comparison as it stands.

First, rho_T has not converged. Between the two highest tap counts it still rises by 2.6 per
cent for biochar and 2.0 per cent for CaO, and the flour series climbs 31.9 per cent between
60 and 70 taps. USP <616> and ASTM D7481 use 500 to 1250 taps, so these values are lower
bounds and HR and CI are under-estimates.

Second, the tap counts are unbalanced across materials, flour mostly at 70, biochar at 60 to
90 and CaO at 60 to 80, while HR varies strongly with tap count within a material (biochar
1.35 at 60 taps against 1.59 at 90). The pooled per-material HR means are therefore
confounded with tap count.

rho_A carries neither caveat, since it is read before any tapping.

## 3. The consequence for the interface criterion

Mass, weight, friction and contact pressure all scale with bulk density, so they change by
the ratios above: biochar x1.053, flour x1.018, CaO x0.614. Drag is unchanged, so the
drag-to-friction ratio scales inversely and rises 63 per cent for CaO.

Refitting the criterion f_D = c_w b + mu_w f_W per unit pipe length on the same 121 runs:

| density set | c_w (Pa) | mu_w | common-coefficient R2 | RMSE (m/s) | material-specific R2 |
|---|---|---|---|---|---|
| literature-selected | 1.540 | 0.303 | 0.544 | 0.944 | 0.585 |
| measured aerated | 1.156 | 0.357 | **0.270** | **1.194** | 0.585 |

The two-coefficient version loses half its explanatory power. The reason is visible in the
ordering a single friction coefficient has to reproduce:

| | CaO | wheat flour | biochar |
|---|---|---|---|
| median critical velocity (m/s) | 6.52 | 5.53 | 4.61 |
| literature density (kg/m3) | 600 | 510 | 300 |
| measured density (kg/m3) | 368.4 | 519.4 | 315.9 |

The literature set ranks the three powders in the same order as the critical velocity, so
weight alone could reproduce that ranking through one coefficient. The measured set does not.
Spearman correlation of density with critical velocity falls from +0.605 to +0.504.

The material-specific version is untouched at R2 0.585 under either density set: the
per-material coefficient simply absorbs the change, with mu_w for CaO moving from 0.259 to
0.422 while biochar and flour stay at 0.13 and 0.24.

**The honest reading is that the density revision does not change what these data can
support. It removes the appearance that a single interface coefficient explained the material
ranking.** That ranking needs a per-material coefficient either way, and the agreement of the
common-coefficient fit was partly a coincidence of the assumed density ordering.

## 4. What is unaffected

Equation 4 of the manuscript does not move at all. The response was changed to the standard
Froude number U/sqrt(gD), which contains no density, so its exponents (0.345 and 0.225), its
material constants (38.3, 72.6, 46.8) and every residual are unchanged. Had the densimetric
form been retained, all three material constants would have had to be refitted.

The collapse-event analysis is also unaffected in its event detection, velocity bracket and
residual-deposit results, none of which use a density. The hill-climb response Fr = U/sqrt(g'D)
does use one, so its material constant would shift, but it selected no material term and no
density group, so the converged form is unchanged.

## 5. What this opens up

The Carr index and Hausner ratio are the first fully measured material descriptors in this
dataset that are not particle size. They are candidates for the material term the hill climb
could not resolve from literature-derived groups alone. Before using them, the tap counts need
balancing across materials and extending to convergence, which is a short bench task.

Note that neither index orders with the critical velocity as measured: CaO has the lowest HR
and CI of the three yet the highest critical velocity. Neither bulk weight nor compressibility
explains the material ranking, which leaves particle size (CaO 12.92 um, the finest, and the
inverse of the velocity ordering) as the descriptor that does track it.
