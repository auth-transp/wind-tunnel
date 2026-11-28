# Fresh analysis – governing quantities and dimensionless groups (28 Nov 2026)

Data basis: 110 runs (latest ≤3 repeats per condition, exp_f_1_25_3 removed); response U_c = wind speed at the
first frame-to-frame height drop ≥10 % of H0 (108 runs; exp_b_half_10_2 and exp_f_1_10_7 never reach 10 %).
Geometry from `reconstruction_3d.csv` (ridge + revolved caps; weighed mass `allexp.initial_mass_g`;
measured poured density 316 / 368 / 519 kg m⁻³ for biochar / CaO / flour).

## 1. Areas (step 1)

| quantity | definition | median (16–84 % band from ρ_b) |
|---|---|---|
| Frontal area A_f | L_c·H + A·a/b (projection normal to the wind) | 419 mm² (373–477) |
| Pipe contact area A_c | L_c·s + π·a·s/2, s = contact arc (πR when the pile wraps past the equator) | 1302 mm² (1159–1418) |
| A_f / A_c | | 0.30 |
| Mean weight pressure on contact M g / A_c | | 18 Pa (range ~6–41) |
| Weight per unit length at section ρ_b g A | | 0.85 N m⁻¹ |

The prism (A_f = V H / A) and ridge+caps frontal areas agree within a few per cent; A_c is model-dependent
(revolution bound lower, prism upper). W/D = 1.08 ± 0.06: every pile covers the whole crown.

## 2. Quantities that may affect U_c (from the Repose literature and the manuscript)

| group | quantity | symbol | status here | source |
|---|---|---|---|---|
| flow | approach velocity at failure | U_c | measured (hot film 1 cm above crown, inside pile height) | – |
| flow | air density, viscosity | ρ_a, ν | ~constant (29–35 °C) | – |
| flow | acceleration / ramp rate | dU/dt | measured per run, 0.016 ± 0.003 m s⁻² (quasi-steady) | Ibrahim 2003 |
| flow | turbulence intensity / structure | Tu | not measured | Zhang 2022 |
| flow | humidity | RH | 45 / 55 % by period, not per run | Ibrahim 2003 |
| flow | local wall shear / acceleration over pile | τ_w | not measured | Pähtz 2020, Shao & Lu 2000 |
| substrate | pipe diameter | D | 21, 31 mm | Cui & Gray 2013; Kalman 2005 |
| substrate | wall friction (galvanised) | μ_w | not measured (identifiable only as μ_w/C_D) | Al-Hashemi 2018 |
| substrate | roughness / surface preparation | k_s | fixed, not characterised | Ibrahim 2003; Boor 2011 |
| deposit | height, width, section area | H, W, A | measured (laser sheet) | – |
| deposit | axial length, volume | L, V | reconstructed from weighed M and ρ_b | Rackl 2018 |
| deposit | frontal / contact area | A_f, A_c | reconstructed | – |
| deposit | flank (repose) angle | θ | measured per run (chord angle) | Al-Hashemi 2018; Yang 2012 |
| deposit | bulk density / packing | ρ_b, φ = ρ_b/ρ_p | measured per material (poured) | Geldart 1973 |
| particle | size d50, mean, span | d | measured per material | Shao & Lu 2000; Geldart 1973 |
| particle | particle density | ρ_p | per material | Shao & Lu 2000 |
| particle | adhesion / surface energy | γ | literature (Shao & Lu 1.65–5×10⁻⁴ kg s⁻²) | Shao & Lu 2000; Reeks & Hall 2001 |
| bulk | cohesion, internal friction | c, φ_i | not measured (shear cell) | Cares-Pacheco & Falk 2023 |
| bulk | flowability | HR, Carr | measured (unconverged tap) | Geldart 2006 |
| deposit | pouring history / consolidation | – | SOP; source of repeat scatter | Ibrahim 2003 |

## 3. Dimensional analysis

Variables (17): U_c, ρ_a, ν, g, D, H, W, L, A, ρ_b, ρ_p, d, γ, c, μ_w, θ, dU/dt (plus Tu, RH, HR already
dimensionless). Base dimensions: M, L, T → 14 independent groups. Repeating set (ρ_a, g, D):

| Π | group | meaning | varies with |
|---|---|---|---|
| Π_U | Fr_D = U_c/√(gD), or densimetric Fr* = U_c/√(g′D), g′ = g(ρ_b−ρ_a)/ρ_a | response | run |
| Π_1 | H/D | pile height vs pipe | run |
| Π_2 | W/D | crown coverage (≈1.08, saturated) | ~constant |
| Π_3 | L/D (or L/W) | axial elongation | run |
| Π_4 | A/D² (or A/H²) | section fullness | run |
| Π_5 | d/D | particle vs pipe scale | material × D |
| Π_6 | ρ_b/ρ_a | weight vs aerodynamic load | material |
| Π_7 | φ = ρ_b/ρ_p | packing | material |
| Π_8 | Bo_p = γ/(ρ_p g d²) | particle adhesion vs weight | material |
| Π_9 | Bo_c = c/(ρ_b g H) | bulk cohesion vs overburden | not measurable |
| Π_10 | μ_w, tan θ | friction | μ_w unknown; θ run |
| Π_11 | Re_D = U D/ν | flow regime (endogenous, 4–17 ×10³, subcritical) | run |
| Π_12 | Γ = (dU/dt) D/U² | acceleration (~10⁻⁵, negligible) | run |
| Π_13 | Tu, RH | turbulence, humidity | not measured |

Physically composite groups from the Coulomb interface balance
½ρ_a C_D U² A_f = μ_w M g + c A_c:

- pile Shields / drag-to-weight number S = ρ_a U_c² A_f /(M g) → S_c = 2μ_w/C_D + (2/C_D)(c A_c/(M g));
- section form S_sec = ρ_a U_c² H /(ρ_b g A) (per unit length, prism limit, = Fr*²·H D/A);
- cohesion-to-weight ratio A_c/(M g) carries the unknown c, so the balance is linear in [M g/A_f, A_c/A_f].

Identifiability: with three powders, Π_5–Π_8 and HR take only three values (Π_5 six), so any material-level
group is collinear with a material constant; at most two material-level degrees of freedom can be
estimated, and their physical attribution is not unique.
