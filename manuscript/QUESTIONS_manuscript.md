# Open questions after applying REVISIONS_manuscript.md

Applied to `manuscript.tex` on 28 Nov 2026: 40 edits covering A1, A2, A4-A13, B1-B8, B10 and the
C table. The items below were **not** applied, or were applied in an adapted form, and need a
decision or a value from the lab record.

---

## 1. Test section dimensions (A3) -- not applied

The manuscript says `test section 50x50 $cm^2$`; the APT abstract says a test volume of
1000 x 400 x 400 mm^3. Nothing in the processed data settles it, so the text is unchanged and
still carries the inline `$cm^2$` typesetting.

**Question.** Which is the test section of the tunnel used for these runs, 500 x 500 mm or
400 x 400 mm? I will then typeset it as `\qtyproduct{...}{\centi\metre}`.

## 2. Velocity ceiling (A2) -- applied with a value from the data, needs confirmation

The revision proposed 10 m/s pending verification. The per-frame record decides it: over all 123
runs the measured velocity never exceeds **8.80 m/s**, no run passes 9 m/s, and the largest
reported critical velocity is also 8.80 m/s, so the upper runs are censored at the ramp ceiling.
Both abstracts now read `0.2 to 8.8 m/s`.

**Question.** Was 12 m/s the nominal capability of the fan rather than the velocity reached in
these runs? If the video record simply stops before the ramp ends, the sentence should describe the
exposure (to 8.8 m/s) and not the tunnel. Also note the smallest non-zero measured velocity is
0.038 m/s, so the stated lower bound of 0.2 m/s is itself nominal.

## 3. Probe position (A4) -- applied, needs confirmation

Added: the probe sat within the frontal height of most deposits, 93 per cent of which exceeded
10 mm, so the reference velocity includes part of the local acceleration over the pile. This
follows from the stated probe height of about 1 cm and the measured heights of 8.1 to 24.6 mm.

**Question.** Where exactly was the hot-film probe, both in height above the crown and in
streamwise position relative to the pile? If it was upstream of the deposit rather than above it,
the sentence needs rewording.

## 4. Ramp rate (A13) -- applied from the data, with one claim dropped

The revision suggested "approximately 1 m/s per minute [verify]" and "the ramp rate was kept
constant throughout the campaign". The first is confirmed: the median rate at the collapse event is
0.94 m/s per minute. The second is not, so it was **not** written: the 5th to 95th percentile range
is 0.47 to 1.52 m/s per minute, a factor of three. The text now reports the median with that range.

**Question.** Was the fan ramp programmed identically in every run? If so, the spread is a property
of the velocity measurement or of where the collapse falls on the ramp, and should be described as
such rather than as a varying rate.

## 5. Form of Equation 4 (A10) -- caveat applied, form unchanged

The abstract, the results and the conclusions now state that the particle-size exponent is not
resolved from zero. Equation 4 itself still carries the 0.225 power.

**Question.** Keep the two-term correlation with the caveat, as now, or demote to the shape-only
form (Table 2, held-out R^2 = 0.538 against 0.579)? The two-term version predicts better; the
shape-only version is the one every coefficient of which is resolved.

## 6. Two references not added (B3, B9, B11) -- not applied

Neither PDF is in the Repose folder, so no claim was written from either. Bibliographic records are
confirmed:

- Kalman H., Satran A., Meir D. and Rabinovich E. (2005), "Pickup (critical) velocity of particles",
  Powder Technology 160, 103-113. DOI: 10.1016/j.powtec.2005.08.009
- Furieri B., Russeil S., Santos J.M. and Harion J.L. (2013), "Effects of non-erodible particles on
  aeolian erosion: wind-tunnel simulations of a sand oblong storage pile", Atmospheric Environment
  79, 672-680. DOI: 10.1016/j.atmosenv.2013.07.026

The revision's intended use of Kalman was that pickup correlations include the pipe diameter
explicitly, which the intro now does not claim; it cites Rabinovich and Kalman (2009) for pickup
from deposits on flat beds, as before.

**Question.** Add either or both, and if so, is there room within the page limit? I would need the
PDFs before writing a sentence about what they report.

## 7. Title spelling -- applied

`BEHAVIOR` became `BEHAVIOUR`, since the body uses British spelling throughout (visualisation,
normalisation, mobilised). The title was hand-edited recently, so flag this if the change was
deliberate.

## 8. Kostoglou and Konstandopoulos (B8) -- applied from the title only

The sentence now reads that the deposit shape is itself set by the cross-flow during growth. The
PDF is not in the folder, so this rests on the title, "Particulate deposit shape evolution on
cylinders in cross-flow at high Stokes numbers".

**Question.** Confirm from the paper, or supply the PDF.

## 9. Documents outside manuscript.tex -- not touched

- `Kakosimos-Abstract.docx` cites Rep. Prog. Phys. 75, 106901 as "Zheng X.-J., Fu L.-T., Bo T.-L.,
  Kok J.F., ...". Crossref gives Kok J.F., Parteli E.J.R., Michaels T.I. and Bou Karam D. (2012).
- The same file defines U_c as the onset of visible destabilisation, which now contradicts the
  manuscript directly, since Section 2.4 states that the flow increases throughout and that
  U_c,rep marks the completion of removal.
- `MEMO_dimensionless_groups_and_benchmarks.md` Section 3 says Boor's monolayers show little
  resuspension up to 25 m/s. The paper gives 40 m/s for the monolayer (resuspension fraction 0.01
  to 0.02); the 25 m/s figure belongs to the surface layer of the multilayer deposit.

**Question.** Do you want these three corrected as well, and is the conference abstract still
editable?

---

## Verifications behind the applied edits

| Item | Source checked | Result |
|---|---|---|
| A1 charges 5 to 30 g | run table | nominal charges are 5, 7, 10, 12, 15, 20, 25, 30 g |
| A5 repeats | 121-run subset | 42 conditions, 1 to 7 repeats, exactly 2 with a single run |
| A6 exclusions | dataset | exp_f_1_30_1 (0.21 m/s) and exp_f_1_25_3 (1.56 m/s), both flour on 31 mm |
| A7 mass per length | rho_b S_0 recomputed | 32.0 to 351.2 g/m, matching the stated 32 to 351 |
| A9 the 0.165 reference | MEMO | 0.165 is the spread of the density-scaled group, 0.228 that of Equation 3 |
| A11 Geldart | Table 1 | CaO d50 12.9 um, mean 22.9 um, packing 0.18, particle density 3340 kg/m^3 |
| B4 stress range | Cares-Pacheco & Falk 2023 PDF | pre-consolidation stresses 0.69 to 88 kPa |
| B4 drag over lift | Reeks & Hall 2001 PDF | tangential adhesive force of order 1/100 of the normal |
| B5 Boor | Boor et al. 2011 PDF | monolayer 0.01 to 0.02 at 40 m/s; canopy 0.04 and 0.13 at 2.5 and 5 m/s, above 0.9 at 10 m/s; surface layer little to 25 m/s |
| B6 Shao & Lu | Shao & Lu 2000 PDF | A_N = 0.0123, gamma recommended 3e-4 (range 1.65e-4 to 5e-4), fitted on 50 to 1800 um |
| B7 humidity | Ibrahim et al. 2003 PDF | little change in adhesion to 30 per cent RH, rapid rise thereafter |
