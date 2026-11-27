# Can the Froude parity be fixed by a different dimensionless group?

Short answer: no, and the diagnosis says why. The narrow band of predicted values is not a
deficiency of the correlation. It is the widest band any correlation can produce on these data.

## 1. The ceiling

For $Fr_c = U_{c,rep}/\sqrt{g'D}$ on the bulk-density basis and the 121 accepted runs:

| quantity | value |
|---|---|
| total spread of $\ln Fr_c$ | 0.165 |
| scatter between repeats of one loading condition | 0.134 |
| attainable $R^2$ (condition-level information only) | 0.333 |
| current model $R^2$ | 0.241, that is 72 per cent of the ceiling |
| attainable spread of the signal, sd of $\ln Fr_c$ | 0.095 |
| spread the present model reproduces, sd of $\ln Fr_c$ | 0.081, that is 85 per cent of it |

Two thirds of the variance of $\ln Fr_c$ is run-to-run irreproducibility at fixed material,
diameter and charge, so a model that spanned the observed 0.34 to 0.87 would be fitting noise.
The present correlation recovers 85 per cent of the spread that is recoverable at all, and the
remaining 15 per cent is the whole of what a better set of groups could add. (The minimum and
maximum of the fitted values, 0.470 and 0.699, happen to resemble a two-standard-deviation band
of an ideal model, 0.469 to 0.686, but those are different statistics and the resemblance is a
coincidence; the standard deviations above are the like-for-like comparison.)

## 2. Alternative groups tested

Seven normalisations were compared on the same 121 runs, scored by the scatter of the group itself
(a group that is constant at the critical state should have the smallest spread).

| group | median | sd of ln | variance removed by a material term |
|---|---|---|---|
| $U/\sqrt{g'D}$ (pipe diameter) | 0.562 | **0.165** | 0.002 |
| $U/\sqrt{g'\sqrt{S_0}}$ | 0.734 | 0.190 | 0.016 |
| $U/\sqrt{g'b}$ (contact arc) | 0.694 | 0.208 | 0.028 |
| $U/\sqrt{g'H_0}$ (pile height) | 0.737 | 0.228 | 0.021 |
| $f_D/f_W$ (drag to weight) | 0.314 | 0.345 | 0.024 |
| $\rho_a U^2/((\rho_b-\rho_a)gH_0)$ | 0.543 | 0.456 | 0.021 |
| $\rho_a U^2/((\rho_b-\rho_a)gd_{50})$ (particle Shields) | 258.7 | 0.721 | 0.713 |

The diameter-based Froude number is already the tightest, and the material term removes 0.2 per
cent of what remains, so it has absorbed essentially all between-powder variation. The
particle-scale Shields number is the worst, and 71 per cent of its spread is material, which is
the signature of a group formed on the wrong length scale.

A cohesion-corrected Froude number was also tried, $U/\sqrt{g'D + \gamma/(\rho_a d_{50})}$, with
$\gamma$ from 1.65 to 10 $\times 10^{-4}$ kg/s$^2$ after Shao and Lu (2000). The residual standard
deviation of the fitted model moves from 0.146 to 0.147, so the cohesion term adds nothing. Its
apparent gain in ceiling $R^2$ (0.333 to 0.420 at the largest $\gamma$) is an artefact: the term
inflates the between-material spread, which the material constant then removes again.

## 3. What the Repose literature offers

**Cui and Gray (2013), granular flow around a circular cylinder.** They non-dimensionalise with
lengths scaled by the cylinder diameter $L$ and velocities by $\sqrt{Lg}$, and report a bow-shock
standoff approximately equal to $1/Fr$. This is independent support for the group that collapsed
best here, and it is the reference that justifies using the pipe diameter rather than the pile
height as the length scale. Worth citing in Section 2.6.

**Shao and Lu (2000), threshold friction velocity.** Their expression
$u_{*t} = \sqrt{A_N(\sigma_p g d + \gamma/(\rho_a d))}$ with $A_N = 0.0123$ gives 0.250, 0.302 and
0.492 m/s for flour, biochar and calcium oxide. Used as a one-parameter predictor,
$U_{c} = u_{*t}/\kappa$, the fitted ratio is $\kappa = 0.060$, which is a plausible friction
velocity ratio for a turbulent boundary layer, but the score is $R^2 = -0.54$, worse than the
mean. It also inverts flour and biochar relative to the measurements. This is the most useful
benchmark in the folder, because it quantifies the gap the paper claims: a particle-scale cohesive
threshold does not transfer to a finite heap.

**Boor, Siegel and Novoselac (2011), experimental methodology for resuspension.** Their monolayer
deposits show very little resuspension up to 25 m/s, and they report that surface layers resuspend
less readily than outer canopy layers. Our finite piles mobilise between 4 and 9 m/s, a factor of
three to six lower, which is direct evidence that the deposit fails collectively rather than
particle by particle, and therefore supports the interface criterion over a detachment model.

**Ibrahim and Dunn (2003), microparticle detachment in turbulent air.** Two findings bear on this
work: detachment rates during flow acceleration exceed steady-state rates by up to two orders of
magnitude, and run-to-run variability is reduced by careful surface preparation. The second is the
citation for the replicate scatter that sets the ceiling in Section 1 above; the first is the
reason the pouring and ramp procedure must be fixed before the scatter can be reduced.

**Cazes et al. (2023), image analysis for time-resolved resuspension.** An automatic
particle-detection algorithm applied to movies of a monolayer under transient airflow. It is the
closest methodological comparator to the contour tracking used here and the natural reference when
describing the image pipeline.

**Rackl et al. (2018) and Müller, Fimbinger and Brand (2021), angle of repose.** Three-dimensional
scanning and an explicit algorithm for determining the angle of repose of bulk heaps. These are
the references for the caveat that the image-derived surface angle is a chord inclination, and
they describe the measurement that would replace it.

## 4. Recommendation

The dimensionless framing should stay as it is, with Cui and Gray cited for the scaling. The
figure should carry the ceiling rather than invite the reader to judge the scatter by eye, either
by annotating the attainable band or by replacing the parity plot with the variance decomposition.
Two benchmarks are worth adding to the discussion: Shao and Lu as the particle-scale threshold
that fails, and Boor and Siegel for the factor of three to six between monolayer and finite-heap
mobilisation. Reducing the scatter itself is an experimental matter, namely fixed pouring,
controlled humidity and more repeats per condition, and no change of dimensionless group
substitutes for it.
