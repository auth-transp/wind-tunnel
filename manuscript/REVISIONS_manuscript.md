# Revisions to manuscript.tex (ROH 2026)

Basis: `manuscript.tex` as of 27 Nov 2026, the Repose literature folder and `MEMO_dimensionless_groups_and_benchmarks.md`.
Line numbers refer to the current file. Apply bottom-up so the line numbers stay valid.
Replacement text is in LaTeX, in British spelling and without em dashes.

- **A** = factual or internal-consistency errors (must fix before submission)
- **B** = citations that misrepresent the source, or missing support
- **C** = language and typesetting

Items marked **[verify]** need a value from the lab records that I could not confirm from the PDFs.

---

## A. Facts and internal consistency

**A1. Abstract L65, Greek abstract L572: deposit mass.**
"Dust piles of 0.5 to 10 g" is not supported. The retained mass was not weighed (L479–480 says it should be in future), and the per-length mass (32–351 g/m, L309) depends on the assumed bulk density.

- L65–66 replace
  `Dust piles of 0.5 to 10 g on the crown of cylindrical pipes were therefore investigated under a cross-flow raised from 0.2 to 12 m/s.`
  with
  `Charges of 5 to 30 g were therefore poured onto the crown of cylindrical pipes and exposed to a cross-flow raised from 0.2 to 12 m/s.`
- L572–573 replace `μελετήθηκαν σωροί σκόνης 0.5 έως 10 g στην κορυφή κυλινδρικών σωλήνων,` with
  `αποτέθηκαν φορτία σκόνης 5 έως 30 g στην κορυφή κυλινδρικών σωλήνων,`

**A2. L66, L573: velocity range [verify].** The thesis and the APT abstract give the tunnel range as about 10 m/s (0–10 m/s ramp over 10 min). Confirm that 12 m/s was actually reached; otherwise write `0.2 to 10 m/s`.

**A3. L128: test section [verify].** "50x50 cm²" conflicts with the APT abstract (test volume 1000 × 400 × 400 mm³). Confirm, then typeset as `\qtyproduct{50 x 50}{\centi\metre}` (or `\qtyproduct{40 x 40}{\centi\metre}`).

**A4. L129: probe position.** The probe sat "approximately 1 cm above the pipe", but median pile heights are 15–19 mm. So the probe was inside the frontal height of the pile, where the flow is accelerated. State where it was relative to the pile and add the caveat after the existing sentence:
`Since the probe was located within the frontal height of the larger piles, the reference velocity includes part of the local acceleration over the deposit.`

**A5. L170–173: number of repeats.** "repeated at least twice" contradicts "between one and seven repeats". The thesis and the Greek extended abstract also say "at least three". Replace L170–174 up to `(median retained section area`:
```latex
For each material and pipe diameter, nominal charges between 5 and 30 g were
poured through a funnel onto the pipe crown. The dataset comprises 42
combinations of material, diameter and charge, with between one and seven
repeats each ([N] conditions with a single run), while only part of the supplied
charge remained on the pipe (median retained section area
```
Fill in [N] from the run table.

**A6. L261: run count.** `(123 runs, one apparatus)` becomes `(121 runs, one apparatus)`.

**A7. L307–309: mass per unit length is derived.** After `The deposited mass per unit pipe length` insert `, estimated as $\rho_b S_0$,`. Within each powder ρ_b is constant, so the Spearman coefficients are unaffected; across powders the values are conditional on Table 1.

**A8. L380–381: R² basis.** 0.605 is the in-sample value on ln Fr, while Table 2 gives 0.579 held out in velocity. Replace `of which Equation 4 reached 0.605, that is 93\%.` with
`of which Equation 4 reached 0.605 in-sample on the logarithmic basis, that is 93\%.`

**A9. L392–394: the 0.165 reference.** The MEMO shows 0.165 is the spread of the density-scaled Froude number, whereas Eq. 3 as defined has a spread of 0.228 (L380). As written, the sentence compares unlike quantities. Replace L393–396 `All produced ... varied.` with:
```latex
With the same density scaling applied to every candidate, so that only the length
scale varied, all produced greater logarithmic scatter than the diameter-based
Froude number, with standard deviations between 0.19 and 0.72 compared to 0.165
(0.228 for Equation 3 without density scaling).
```

**A10. Size exponent not resolved: abstract L71, L373, conclusions L473–475.** The bootstrap interval [−0.01, 0.43] includes zero, and the shape-only model (Table 2, R² 0.538) is the conservative form.

- L71–72 replace `the same balance scales ... within a factor of 1.27.` with
  `the same balance scaled with the section shape to the 0.345 power, while a weaker dependence on relative particle size (0.225 power) was not resolved from zero, and the correlation predicted 90\% of runs within a factor of 1.27.`
- L373 replace `However, the fact that size exponent's range includes zero implies missing or omitting physics that need to be further investigated.` with
  `However, the interval of the size exponent includes zero, so three powders and two diameters do not resolve the particle-size dependence, which is therefore retained as a provisional term.`
- L473–475 replace `scaling with section shape and relative particle size to the powers 0.35 and 0.23, respectively.` with
  `scaling with section shape to the power 0.35, while the relative particle size (power 0.23) remained unresolved.`
- Greek L577: mirror the change (`... με εκθέτη 0.345 για το σχήμα της διατομής, ενώ η εξάρτηση από το σχετικό μέγεθος σωματιδίων (εκθέτης 0.225) δεν διακρίθηκε στατιστικά από το μηδέν, ...`).

**A11. L137–139: Geldart group, which also conflicts with L300 "most cohesive".** Geldart (1973) defines Group C as powders that are "in any way cohesive". Calcium oxide (d50 12.9 µm, packing fraction 0.18) is at best borderline A/C. Replace `All three powders fall ... curved substrate.` with:
```latex
On mean diameter, flour and biochar fall within Geldart Group A, whereas calcium
oxide lies at the boundary with the cohesive Group C, and below it on median
diameter (Geldart, 1973), consistent with its packing fraction of 0.18
(Table~\ref{tab:props}). As shown later, this classification does not by itself
predict resistance to aerodynamic removal from a curved substrate.
```
Check the CaO position on the Geldart diagram (Δρ ≈ 3.3 g/cm³) before submission.

**A12. Identifiability of μ_w: L226–229 and L348–350.** In Eq. 2 the data identify c_w/C_D and μ_w ρ_b/C_D, not μ_w alone. This is why μ_w moved from 0.202 to 0.303 when the density basis changed. After L229 `... internal failure and surface erosion.` add:
```latex
Since $\rho_b$ and $C_D$ enter Equation~2 only through the products
$\mu_w\rho_b$ and $\rho_a C_D$, the velocity data identify $c_w/C_D$ and
$\mu_w\rho_b/C_D$, so the reported coefficients are conditional on the adopted
bulk density and drag coefficient.
```
At L349 replace `and an independent interface shear test,` with
`and an independent measurement of the wall friction on galvanised steel, for example by the tilting-plate method (Al-Hashemi and Al-Amoudi, 2018),`

**A13. Ramp rate missing from Methods (L128).** After `Air velocity was increased through a controlled ramp of the fan frequency` add `at approximately 1 m/s per minute [verify]`. Then add at the end of §2.4:
`The ramp rate was kept constant throughout the campaign, since detachment rates during flow acceleration can exceed steady-state rates by up to two orders of magnitude (Ibrahim et al., 2003).`

---

## B. Citation accuracy and support

**B1. §2.4, L192–202: Pähtz "cessation" is misapplied.** Pähtz et al. (2020) define cessation as transport stopping under *decreasing* flow. Here the flow increases throughout.

- L192 title becomes `\subsection{Reported critical velocity}`
- L198–200 replace `Within the distinction ... corresponds to the cessation side.` with:
```latex
This observable differs from the cessation threshold of P\"ahtz et al. (2020),
which refers to transport ceasing under decreasing flow, since herein the flow
increases throughout and $U_{c,rep}$ marks the completion of removal, that is
the collapse of the pile, during the ramp.
```

**B2. §2.6, L241–244: Cui & Gray scale the grain velocity, not the air velocity.** Keep the citation (as the MEMO recommends) but state its scope. Replace `The pipe diameter was selected ... respectively.` with:
```latex
The pipe diameter was selected as the characteristic length since it produced
the smallest scatter among the length scales tested (Section 3.4). A similar
convention, with lengths scaled by the cylinder diameter $L$ and velocities by
$\sqrt{Lg}$, is used for granular avalanches around a circular cylinder by Cui
and Gray (2013), although there the scaled velocity is that of the grains rather
than of the driving air.
```

**B3. Intro L100–103: Cares-Pacheco & Falk give the internal yield locus at kPa, not the wall interface.** Replace `Empirical studies ... powder--pipe interface.` with:
```latex
Empirical correlations for pickup from deposits include the pipe diameter
explicitly (Kalman et al., 2005; Rabinovich and Kalman, 2009), while the
Mohr--Coulomb yield locus, $|\tau| = \mu\sigma + c$, remains the simplest
description of resistance in a powder (Cares-Pacheco and Falk, 2023) and is
applied herein at the powder--pipe interface.
```

**B4. §3.3, after L347: scope of Cares-Pacheco & Falk and support from Reeks & Hall.** After `(Ziskind, 2006).` insert:
```latex
Cares-Pacheco and Falk (2023) found that adhesion rather than friction governs
the yield of industrial powders, but within the bulk and at consolidation
stresses of 0.69 to 88 kPa, whereas the interface stresses herein were 21 to
135 Pa, so their finding does not transfer directly to a poured pile on steel.
Moreover, the tangential resistance measured by Reeks and Hall (2001) was of
order 1/100 of the normal adhesive force, so removal is governed by drag rather
than lift, consistent with a drag-based balance.
```

**B5. L421–425: Boor et al. misdescribed.** They ran experiments, not a model; monolayers barely resuspended up to 40 m/s; "up to 25 m/s" refers to the *surface layer of a multilayer* deposit. Their canopy result supports the paper, on the same substrate. Replace `Similarly, applying the approach of Boor ... (a factor of three to six lower).` with:
```latex
Similarly, Boor et al. (2011) observed almost no resuspension from sparse
monolayers on galvanised sheet metal at velocities up to 40 m/s, whereas the
outer (canopy) layer of a multilayer deposit on the same substrate resuspended
from 2.5 m/s and was almost entirely removed by 10 m/s. The piles examined
herein were mobilised between 4 and 9 m/s, which places them with the
multilayer canopy rather than with the monolayer.
```
Keep the following sentence (`Together, these comparisons ...`).

**B6. L412–420: Shao & Lu details and validity.** Replace L414–416 from `$u_{*t} = ...$` to `respectively.` with:
```latex
$u_{*t} = \sqrt{A_N(\sigma_p g d + \gamma/\rho_a d)}$, with $\sigma_p = \rho_p/\rho_a$,
$d = d_{50}$, $A_N = 0.0123$ and $\gamma = 3\times10^{-4}$ kg/s$^2$, gave 0.250,
0.302 and 0.492 m/s for flour, biochar and calcium oxide, respectively, although
the expression was calibrated mainly on particles larger than about 50 \si{\micro\metre},
so biochar and calcium oxide lie outside its validated range.
```
- L417: rename the ratio from κ (which clashes with the von Kármán constant) to β, in both places.
- L399–400: state the γ range that was tested. The MEMO gives 1.65–10 × 10⁻⁴ kg/s², i.e. beyond Shao & Lu's 1.65–5 × 10⁻⁴.

**B7. L386–388: Ibrahim et al. support humidity and acceleration effects explicitly.** Replace `Further reduction therefore requires ... (Ibrahim et al., 2003).` with:
```latex
Further reduction therefore requires control of the deposition procedure, ramp
rate and humidity, rather than the addition of another dimensionless group.
In particular, Ibrahim et al. (2003) reported that adhesion changes little up to
30\% relative humidity but increases rapidly above it, whereas the present runs
were performed at 45 to 55\%.
```
Also, at L131 after `no pattern was observable` add `, although both periods lie in the humidity range where adhesion is most sensitive (Ibrahim et al., 2003)`.

**B8. L96: Kostoglou & Konstandopoulos [verify].** Their paper concerns deposit *growth* by impaction at high Stokes numbers (the PDF is not in the Repose folder). If so, write `for which the deposit shape is itself set by the cross-flow during growth`.

**B9. Intro after L99 (optional): the nearest heap analogue is missing.**
```latex
The closest analogue is the wind erosion of open storage piles, for which
wind-tunnel studies have tracked the evolution of pile shape and emitted mass
(Furieri et al., 2013), although at scales where substrate curvature plays no role.
```

**B10. Conclusions L478–482: future work.** Replace L478 first sentence and L480–482 with:
```latex
Forthcoming experiments should first reduce the run-to-run variability, by fixing
the pouring procedure and ramp rate and by controlling humidity.
```
```latex
Further work should include direct reconstruction of pile geometry (e.g. with an
additional laser sheet), an independent measurement of the wall-friction
coefficient, characterisation of the approaching turbulence (Zhang et al., 2022)
and of the local flow field, additional pipe diameters and materials, and
assessment of humidity effects.
```

**B11. References to add** (alphabetical position):
```latex
Furieri B., Russeil S., Santos J.M. and Harion J.L. (2013), ``Effects of
non-erodible particles on aeolian erosion: wind-tunnel simulations of a sand
oblong storage pile'', Atmospheric Environment 79, 672--680.
DOI: 10.1016/j.atmosenv.2013.07.026.

Kalman H., Satran A., Meir D. and Rabinovich E. (2005), ``Pickup (critical)
velocity of particles'', Powder Technology 160, 103--113. DOI: [verify].
```
Check that Kalman 2005 and Rabinovich & Kalman 2009 support B3; neither PDF is in the Repose folder.

---

## C. Language and typesetting

| Line | Current | Replacement |
|---|---|---|
| 48 | `BEHAVIOR OF PARTICLE DEPOSITS` | `BEHAVIOUR OF PARTICLE DEPOSITS` (British spelling used elsewhere) |
| 70 | `since removing it costs only 1.1\%` | `since removing it increases the residual sum of squares by only 1.1\%` |
| 128 | `test section 50x50 $cm^2$` | see A3 |
| 129 | `Although, the measured velocity cannot directly describe the wall shear stress or the accelerated flow around the deposit it does serve as a reference velocity for the devised correlations.` | `Although the measured velocity does not describe the wall shear stress or the accelerated flow around the deposit, it serves as the reference velocity for the correlations developed herein.` |
| 131 | whole paragraph | `Since the facility has no climate control, the campaign was carried out in two periods, with air temperatures of \qtyrange{32}{35}{\celsius} and \qtyrange{29}{34}{\celsius} and mean relative humidities of 45 and 55\%, respectively. No systematic difference was observed between repeats from the two periods [+ B7 clause], although humidity is expected to affect cohesion. Even when the samples are stored under controlled conditions, the preparation time before each run is sufficient for them to equilibrate with the ambient air.` |
| 206–207 | `The deposit's axial extent ... expressed per unit pipe length:` | `The axial extent of the deposit was not measured, and attempts to reconstruct a three-dimensional deposit from the retained mass could not separate the geometry from the assumed bulk density. To avoid this circular dependence, all forces are henceforth expressed per unit pipe length:` |
| 217 | `Note that $w$ is a measured profile width rather than a directly measured contact chord, therefore the resulting arc $b$ remains a geometric proxy.` | `Since $w$ is a profile width rather than a measured contact chord, the resulting arc $b$ remains a geometric proxy.` |
| 208–237, 365 | equations unlabelled; text uses "Equation 2/3/4" | add `\label{eq:forces}`, `\label{eq:criterion}`, `\label{eq:froude}`, `\label{eq:corr}` and use `Equation~\ref{...}` at L312, L381, L393, L430 |
| 343 | `In other words, the one-coefficient friction law` | `Correspondingly, the one-coefficient friction law` |
| 408 | `Although the former shows better predictive accuracy the latter provides a simpler description.` | `The former is therefore the more accurate predictor, whereas the latter provides the simpler mechanistic description.` |
| 478 | `improving the measurements variance` | see B10 |
| 481 | `(eg with an additional laser sheet)` | `(e.g. with an additional laser sheet)` |
| 577 | `συμμετοχή της συναφειας` | `συμμετοχή της συνάφειας` |

---

## Outside manuscript.tex

- `literature/Kakosimos-Abstract.pdf` (Greek extended abstract): the reference "Zheng X.-J., Fu L.-T., Bo T.-L., Kok J.F., …" for Rep. Prog. Phys. 75, 106901 should read **Kok J.F., Parteli E.J.R., Michaels T.I. and Bou Karam D. (2012)**, "The physics of wind-blown sand and dust".
- In the same file, U_c is defined as the onset of visible destabilisation. That conflicts with the end-of-removal definition in §2.4.
- `MEMO_dimensionless_groups_and_benchmarks.md` §3 says Boor's monolayers show little resuspension "up to 25 m/s"; the paper says up to 40 m/s for monolayers, while 25 m/s refers to the multilayer surface layer (see B5).
