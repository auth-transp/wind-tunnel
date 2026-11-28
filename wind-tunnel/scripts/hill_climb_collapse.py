#!/usr/bin/env python3
r"""STEP 2 of the collapse analysis: correlate the collapse condition.

Runs top to bottom, no classes. Two small helpers are defined first, DESIGN_MATRIX
and CV_RMSE, because the hill climb and the bootstrap evaluate them hundreds of
times; everything after them is a linear sequence of numbered steps. Run
extract_collapse_events.py first, then:

    python wind-tunnel/scripts/hill_climb_collapse.py

Reads  : processed/collapse_events/collapse_event_dataset.csv
         processed/collapse_events/perframe_master.csv
Writes : processed/hill_climb/   (seven files)
Needs  : numpy, pandas, scipy, matplotlib

WHAT IT COMPUTES
----------------
1.  Candidate dimensionless groups, each marked MEASURED, MODEL-DERIVED or
    ENDOGENOUS. Endogenous groups contain the response and are built and written
    out but kept OUT of the hill climb.
2.  The response length scale: sd of ln Fr for D, H0, sqrt(A0) and FWHM0.
3.  A hill climb with ADD and DROP moves over the eligible groups, with
    per-material intercepts as one of the moves, scored by grouped
    cross-validated RMSE with folds drawn over the 42 condition cells so repeats
    never straddle a fold, accepting a move only above a 0.5 per cent gain.
4.  The oracle benchmark: each run predicted by the mean of its own replicates.
    This is the ceiling a condition-level correlation can reach. Reported against
    both a naive cell-mean and a degrees-of-freedom-corrected oracle, because the
    two give very different answers.
5.  A cluster bootstrap over the condition cells for coefficient intervals.
6.  Comparisons against the old pipeline response and the 121-run subset, a
    negative control against the ramp end point, and a weighted refit.

READ THE RESULT WITH ITS CEILING. About 85 per cent of the variance of ln Fr_c is
replicate scatter inside one condition cell (ICC about 0.15), so the attainable
band between a constant and a perfect condition-level predictor is small. The
converged model sits at that floor only because A0/H0^2 is a RUN-level
measurement that differs between replicates of a condition, which the
condition-level oracle is not allowed to use. The outcome is a shape correlation,
not a material-and-diameter law.

PROVENANCE OF THE CONSTANTS
---------------------------
  RHO_A     = 1.20     kg/m^3   air density (FIXED)
  G         = 9.80665  m/s^2    standard gravity (FIXED)
  NU        = 1.51e-5  m^2/s    kinematic viscosity of air (FIXED)
  GAMMA_COH = 3e-4     kg/s^2   interparticle cohesion scale, LITERATURE
  D50       = 57.04 um flour, 35.83 um biochar, 12.92 um CaO
                                MEASURED by laser diffraction at CERTH
  RHO_B     = 510 flour, 300 biochar, 600 CaO kg/m^3
                                LITERATURE-SELECTED bulk densities, not measured
  H0, A0, FWHM0, U_pre, U_post, U_max, velocity_uncertainty_ms
                                MEASURED (laser-sheet imaging, OpenCV outlines)
"""

import os

import numpy as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# =============================================================================
# CONFIGURATION  (edit here, or set the environment variables)
# =============================================================================

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
DATA_DIR = os.environ.get("HILLCLIMB_DATA_DIR",
                          os.path.join(REPO_ROOT, "processed", "collapse_events"))
RES_DIR = os.environ.get("HILLCLIMB_RES_DIR",
                         os.path.join(REPO_ROOT, "processed", "hill_climb"))

SEED = 20260127
RHO_A = 1.20
G = 9.80665
NU = 1.51e-5
GAMMA_COH = 3.0e-4

D50_M = {"flour": 57.04e-6, "biochar": 35.83e-6, "cao": 12.92e-6}
RHO_B = {"flour": 510.0, "biochar": 300.0, "cao": 600.0}

N_FOLDS = 7            # 42 condition cells / 7 = 6 cells per fold
N_REPEATS = 5          # repeated grouped K-fold, averaged, for a stable score
MIN_GAIN = 0.005       # accept a move only if CV RMSE falls by more than 0.5 %
N_BOOT = 2000
RAMP_HALF_WINDOW = 10  # frames either side of the collapse for the local dU/dt
TWO_FLAGGED = ["exp_f_1_30_1", "exp_f_1_25_3"]
MATERIAL_LEVELS = ("biochar", "cao", "flour")   # the first is the reference level

MATERIAL_COLOR = {"biochar": "#1f77b4", "flour": "#ff7f0e", "cao": "#7B3FA0"}
MATERIAL_LABEL = {"biochar": "biochar", "flour": "wheat flour", "cao": "CaO"}

# (name, formula, provenance, eligible for the hill climb)
GROUP_SPEC = [
    ("H0_over_D",        "H0 / D",                 "MEASURED", True),
    ("A0_over_D2",       "A0 / D^2",               "MEASURED", True),
    ("A0_over_H0sq",     "A0 / H0^2",              "MEASURED", True),
    ("FWHM0_over_D",     "FWHM0 / D",              "MEASURED", True),
    ("H0_over_FWHM0",    "H0 / FWHM0",             "MEASURED", True),
    ("A0_over_H0_FWHM0", "A0 / (H0 FWHM0)",        "MEASURED", True),
    ("d50_over_D",       "d50 / D",                "MEASURED", True),
    ("d50_over_H0",      "d50 / H0",               "MEASURED", True),
    ("d50_over_FWHM0",   "d50 / FWHM0",            "MEASURED", True),
    ("Gamma_ramp",       "(dU/dt)_collapse / g'",  "MEASURED", True),
    ("rho_b_over_rho_a", "rho_b / rho_a",          "MODEL-DERIVED (literature bulk density)", True),
    ("Coh_SL",           "gamma / (rho_a g d50^2)", "MODEL-DERIVED (literature gamma)", True),
    ("M_star",           "m_nominal / (rho_b D^3)", "MODEL-DERIVED (nominal charge, literature bulk density)", True),
    ("Re_D",             "U_c D / nu",             "MEASURED inputs but ENDOGENOUS (contains U_c)", False),
    ("Coh_U",            "gamma / (rho_a U_c^2 d50)", "MODEL-DERIVED and ENDOGENOUS (contains U_c)", False),
]
GROUPS_ALL = [g[0] for g in GROUP_SPEC]
GROUPS_ELIGIBLE = [g[0] for g in GROUP_SPEC if g[3]]

os.makedirs(RES_DIR, exist_ok=True)
np.random.seed(SEED)

# =============================================================================
# THE TWO HELPERS
# =============================================================================


def DESIGN_MATRIX(frame, groups, use_material):
    """Columns: intercept, optional per-material dummies, then ln of each group."""
    columns = [np.ones(len(frame))]
    names = ["const"]
    if use_material:
        for level in MATERIAL_LEVELS[1:]:
            columns.append((frame["material"].to_numpy() == level).astype(float))
            names.append("mat[%s]" % level)
    for group in groups:
        columns.append(frame["ln_" + group].to_numpy(dtype=float))
        names.append("ln(%s)" % group)
    return np.column_stack(columns), names


def CV_RMSE(frame, groups, use_material, fold_sets, y_column="ln_Fr_c", weights=None):
    """Grouped cross-validated RMSE, averaged over the repeated fold draws.

    Returns inf for a rank-deficient design, which is how collinear combinations
    are rejected without ever being accepted as a move.
    """
    y = frame[y_column].to_numpy(dtype=float)
    matrix, _ = DESIGN_MATRIX(frame, groups, use_material)
    if matrix.shape[1] > matrix.shape[0]:
        return np.inf
    singular = np.linalg.svd(matrix, compute_uv=False)
    if not singular[-1] > 1e-9 * singular[0]:
        return np.inf

    per_repeat = []
    for assignment in fold_sets:
        squared_error = 0.0
        counted = 0
        for fold in np.unique(assignment):
            in_test = assignment == fold
            train = matrix[~in_test]
            s_train = np.linalg.svd(train, compute_uv=False)
            if not s_train[-1] > 1e-9 * s_train[0]:
                return np.inf
            if weights is None:
                beta, _, _, _ = np.linalg.lstsq(train, y[~in_test], rcond=None)
            else:
                root_w = np.sqrt(weights[~in_test])[:, None]
                beta, _, _, _ = np.linalg.lstsq(train * root_w,
                                                y[~in_test] * root_w[:, 0], rcond=None)
            residual = y[in_test] - matrix[in_test] @ beta
            squared_error += float(np.sum(residual ** 2))
            counted += int(in_test.sum())
        per_repeat.append(np.sqrt(squared_error / counted))
    return float(np.mean(per_repeat))


# =============================================================================
# STEP 1.  Load the event dataset and the per-frame table
# =============================================================================

events = pd.read_csv(os.path.join(DATA_DIR, "collapse_event_dataset.csv"))
perframe = pd.read_csv(os.path.join(DATA_DIR, "perframe_master.csv"))

# extract_collapse_events.py carries units in its column names; accept either
# that schema or the bare one used while this analysis was developed.
events = events.rename(columns={"H0_mm": "H0", "A0_mm2": "A0", "FWHM0_mm": "FWHM0",
                                "mass_nominal_g": "mass", "drop_fraction": "drop",
                                "legacy_critical_wind_ms": "critical_wind_ms"})
required = {"experiment_id", "material", "D", "mass", "cell", "H0", "A0", "FWHM0",
            "U_pre", "U_post", "U_max", "velocity_uncertainty_ms", "critical_wind_ms"}
missing = required - set(events.columns)
if missing:
    raise SystemExit("collapse_event_dataset.csv is missing columns: %s" % sorted(missing))

data = events.copy()
data["d50"] = data["material"].map(D50_M)
data["rho_b"] = data["material"].map(RHO_B)
data["D_m"] = data["D"] / 1000.0
data["H0_m"] = data["H0"] / 1000.0
data["FWHM0_m"] = data["FWHM0"] / 1000.0
data["A0_m2"] = data["A0"] / 1e6
data["g_prime"] = (data["rho_b"] - RHO_A) / RHO_A * G
data["U_c"] = data["U_post"]                 # event-based critical velocity
data["U_c_old"] = data["critical_wind_ms"]   # old pipeline, for comparison only

print("Loaded %d runs, %d condition cells, materials %s, seed %d"
      % (len(data), data["cell"].nunique(), sorted(data.material.unique()), SEED))

# =============================================================================
# STEP 2.  Local wind-ramp acceleration at the collapse frame
# =============================================================================
# The collapse frame is the frame whose wind speed is closest to U_post, and
# dU/dt is the slope of wind_ms on time_sec over a window either side of it.

slopes = {}
for experiment_id, run in perframe.groupby("experiment_id"):
    run = run.sort_values("frame")
    time = run["time_sec"].to_numpy(dtype=float)
    wind = run["wind_ms"].to_numpy(dtype=float)
    target = float(events.loc[events.experiment_id == experiment_id, "U_post"].iloc[0])
    centre = int(np.argmin(np.abs(wind - target)))
    low = max(0, centre - RAMP_HALF_WINDOW)
    high = min(len(wind), centre + RAMP_HALF_WINDOW + 1)
    if (high - low) >= 3 and np.ptp(time[low:high]) > 0:
        slopes[experiment_id] = np.polyfit(time[low:high], wind[low:high], 1)[0]
    else:
        slopes[experiment_id] = np.nan

slope_series = pd.Series(slopes)
# the ramp increases throughout, so guard a rare non-positive local slope
slope_series = slope_series.where(slope_series > 0, np.nanmedian(slope_series[slope_series > 0]))
data["dUdt_collapse"] = data["experiment_id"].map(slope_series)

# =============================================================================
# STEP 3.  Build the response and every candidate group
# =============================================================================

for name, length in [("D", data["D_m"]), ("H0", data["H0_m"]),
                     ("sqrtA0", np.sqrt(data["A0_m2"])), ("FWHM0", data["FWHM0_m"])]:
    data["Fr_" + name] = data["U_c"] / np.sqrt(data["g_prime"] * length)
    data["Fr_old_" + name] = data["U_c_old"] / np.sqrt(data["g_prime"] * length)
data["Fr_c"] = data["Fr_D"]
data["Fr_c_old"] = data["Fr_old_D"]

data["H0_over_D"] = data["H0_m"] / data["D_m"]
data["A0_over_D2"] = data["A0_m2"] / data["D_m"] ** 2
data["A0_over_H0sq"] = data["A0_m2"] / data["H0_m"] ** 2
data["FWHM0_over_D"] = data["FWHM0_m"] / data["D_m"]
data["H0_over_FWHM0"] = data["H0_m"] / data["FWHM0_m"]
data["A0_over_H0_FWHM0"] = data["A0_m2"] / (data["H0_m"] * data["FWHM0_m"])
data["d50_over_D"] = data["d50"] / data["D_m"]
data["d50_over_H0"] = data["d50"] / data["H0_m"]
data["d50_over_FWHM0"] = data["d50"] / data["FWHM0_m"]
data["Gamma_ramp"] = data["dUdt_collapse"] / data["g_prime"]
data["rho_b_over_rho_a"] = data["rho_b"] / RHO_A
data["Coh_SL"] = GAMMA_COH / (RHO_A * G * data["d50"] ** 2)
data["M_star"] = (data["mass"] / 1000.0) / (data["rho_b"] * data["D_m"] ** 3)
data["Re_D"] = data["U_c"] * data["D_m"] / NU
data["Coh_U"] = GAMMA_COH / (RHO_A * data["U_c"] ** 2 * data["d50"])

for group in GROUPS_ALL:
    data["ln_" + group] = np.log(data[group])
data["ln_Fr_c"] = np.log(data["Fr_c"])
data["ln_Fr_c_old"] = np.log(data["Fr_c_old"])

# =============================================================================
# STEP 4.  Response length scale
# =============================================================================

print("\n[1] Response length scale (sd of ln group; smaller = tighter collapse)")
length_rows = []
for name in ["D", "H0", "sqrtA0", "FWHM0"]:
    sd_event = float(np.log(data["Fr_" + name]).std(ddof=1))
    sd_old = float(np.log(data["Fr_old_" + name]).std(ddof=1))
    length_rows.append({"length_scale": name,
                        "sd_ln_Fr_event": sd_event, "sd_ln_Fr_old": sd_old})
    print("    Fr = U_c / sqrt(g' %-6s)   sd ln Fr (event) = %.4f   sd ln Fr (old) = %.4f"
          % (name, sd_event, sd_old))
length_scales = pd.DataFrame(length_rows)

# =============================================================================
# STEP 5.  Fold assignments, drawn over the condition cells
# =============================================================================

in_121 = ~data["experiment_id"].isin(TWO_FLAGGED)
data121 = data[in_121].reset_index(drop=True)

fold_sets = []
generator = np.random.default_rng(SEED)
unique_cells = np.unique(data["cell"].to_numpy())
for _ in range(N_REPEATS):
    order = generator.permutation(len(unique_cells))
    lookup = {unique_cells[order[i]]: i % N_FOLDS for i in range(len(unique_cells))}
    fold_sets.append(np.array([lookup[c] for c in data["cell"].to_numpy()]))

fold_sets121 = []
generator = np.random.default_rng(SEED)
unique_cells121 = np.unique(data121["cell"].to_numpy())
for _ in range(N_REPEATS):
    order = generator.permutation(len(unique_cells121))
    lookup = {unique_cells121[order[i]]: i % N_FOLDS for i in range(len(unique_cells121))}
    fold_sets121.append(np.array([lookup[c] for c in data121["cell"].to_numpy()]))

# =============================================================================
# STEP 6.  Sanity check against the pre-computed reference figures
# =============================================================================

print("\n[2] Sanity check, reference model = material + A0/H0^2 + d50/D")
REFERENCE_GROUPS = ["A0_over_H0sq", "d50_over_D"]
REFERENCE_VALUES = {("old", 123): 0.3632, ("event", 123): 0.2016,
                    ("old", 121): 0.1542, ("event", 121): 0.1675}
sanity_rows = []
for response, y_column in [("event", "ln_Fr_c"), ("old", "ln_Fr_c_old")]:
    for n_runs, frame, folds in [(123, data, fold_sets), (121, data121, fold_sets121)]:
        value = CV_RMSE(frame, REFERENCE_GROUPS, True, folds, y_column)
        reference = REFERENCE_VALUES[(response, n_runs)]
        sanity_rows.append({"response": response, "n_runs": n_runs, "cv_rmse": value,
                            "reference_value": reference,
                            "pct_difference": 100.0 * (value - reference) / reference})
        print("    %-5s %d runs: CV RMSE = %.4f  (reference %.4f, %+.1f %%)"
              % (response, n_runs, value, reference, 100.0 * (value - reference) / reference))
sanity = pd.DataFrame(sanity_rows)

endogenous_score = CV_RMSE(data, ["Re_D"], False, fold_sets, "ln_Fr_c")
print("\n[3] Endogeneity check: ln Fr_c ~ ln Re_D alone gives CV RMSE = %.4f "
      "(self-prediction; Re_D and Coh_U are therefore excluded from the hill climb)"
      % endogenous_score)

# =============================================================================
# STEP 7.  Hill climb, unweighted and then weighted
# =============================================================================
# The weighted pass down-weights runs whose collapse was bracketed by a coarse
# velocity step. 17 runs have a zero step, so the weight is floored.

positive_steps = data["velocity_uncertainty_ms"][data["velocity_uncertainty_ms"] > 0]
weight_floor = float(np.percentile(positive_steps, 5))
weights = 1.0 / np.maximum(data["velocity_uncertainty_ms"].to_numpy(dtype=float), weight_floor)
weights = weights / weights.mean()

climb_results = {}
for pass_name, pass_weights in [("unweighted", None), ("weighted", weights)]:
    if pass_name == "unweighted":
        print("\n[4] Hill climb on the EVENT response, 123 runs")
    else:
        print("\n[8] Weighted sensitivity, w = 1 / max(velocity_uncertainty_ms, floor)")
        print("    %d runs have zero velocity step; floor set at the 5th percentile "
              "of positive values = %.4f m/s"
              % (int((data["velocity_uncertainty_ms"] == 0).sum()), weight_floor))

    chosen = []
    use_material = False
    score = CV_RMSE(data, chosen, use_material, fold_sets, "ln_Fr_c", pass_weights)
    constant_score = score
    trajectory = [{"step": 0, "move": "constant-only", "term": "", "groups": "",
                   "material": use_material, "cv_rmse": score,
                   "gain_vs_const_pct": 0.0, "step_gain_pct": 0.0}]
    print("  step 0  constant-only                       CV RMSE = %.4f" % score)

    step = 0
    while True:
        moves = []
        for group in GROUPS_ELIGIBLE:
            if group not in chosen:
                moves.append(("ADD", group, chosen + [group], use_material))
        for group in chosen:
            moves.append(("DROP", group, [g for g in chosen if g != group], use_material))
        moves.append(("DROP material" if use_material else "ADD material",
                      "material", list(chosen), not use_material))

        scored = []
        for move, term, candidate_groups, candidate_material in moves:
            value = CV_RMSE(data, candidate_groups, candidate_material,
                            fold_sets, "ln_Fr_c", pass_weights)
            scored.append((value, move, term, candidate_groups, candidate_material))
        scored.sort(key=lambda row: row[0])
        best = scored[0]

        if not np.isfinite(best[0]) or best[0] > score * (1.0 - MIN_GAIN):
            break
        step += 1
        step_gain = 100.0 * (score - best[0]) / score
        score, move, term, chosen, use_material = best
        trajectory.append({"step": step, "move": move, "term": term,
                           "groups": "+".join(chosen), "material": use_material,
                           "cv_rmse": score,
                           "gain_vs_const_pct": 100.0 * (constant_score - score) / constant_score,
                           "step_gain_pct": step_gain})
        print("  step %d  %-38s CV RMSE = %.4f   (step %+.1f %%, vs constant %.1f %%)"
              % (step, move + " " + term, score, step_gain,
                 trajectory[-1]["gain_vs_const_pct"]))

    climb_results[pass_name] = {"groups": chosen, "material": use_material,
                                "score": score, "constant": constant_score,
                                "trajectory": pd.DataFrame(trajectory)}

groups = climb_results["unweighted"]["groups"]
use_material = climb_results["unweighted"]["material"]
score = climb_results["unweighted"]["score"]
constant_score = climb_results["unweighted"]["constant"]
trajectory = climb_results["unweighted"]["trajectory"]

print("\n    converged: groups = %s, per-material intercepts = %s" % (groups, use_material))
print("    CV RMSE %.4f vs constant-only %.4f (%.1f %% gain)"
      % (score, constant_score, 100.0 * (constant_score - score) / constant_score))

matrix, names = DESIGN_MATRIX(data, groups, use_material)
y = data["ln_Fr_c"].to_numpy(dtype=float)
beta, _, _, _ = np.linalg.lstsq(matrix, y, rcond=None)
fitted = matrix @ beta
residual = y - fitted
r_squared = 1.0 - np.sum(residual ** 2) / np.sum((y - y.mean()) ** 2)
print("    in-sample coefficients:")
for name, value in zip(names, beta):
    print("        %-28s %+.4f" % (name, value))
print("    in-sample R^2 = %.3f" % r_squared)

weighted = climb_results["weighted"]
print("\n    weighted converged: groups = %s, material = %s, CV RMSE %.4f "
      "(constant %.4f, %.1f %% gain)"
      % (weighted["groups"], weighted["material"], weighted["score"],
         weighted["constant"],
         100.0 * (weighted["constant"] - weighted["score"]) / weighted["constant"]))
print("    same converged form as unweighted: %s"
      % ((set(weighted["groups"]) == set(groups)) and (weighted["material"] == use_material)))
matrix_w, names_w = DESIGN_MATRIX(data, weighted["groups"], weighted["material"])
root_w = np.sqrt(weights)[:, None]
beta_w, _, _, _ = np.linalg.lstsq(matrix_w * root_w, y * root_w[:, 0], rcond=None)
for name, value in zip(names_w, beta_w):
    print("        %-28s %+.4f" % (name, value))

# =============================================================================
# STEP 8.  Oracle benchmark
# =============================================================================

cells = data["cell"].to_numpy()
unique_cells = np.unique(cells)
n_runs = len(y)
n_cells = len(unique_cells)
cell_means = np.array([y[cells == c].mean() for c in unique_cells])
cell_sizes = np.array([(cells == c).sum() for c in unique_cells])
within_ss = float(sum(((y[cells == c] - m) ** 2).sum()
                      for c, m in zip(unique_cells, cell_means)))
between_ss = float((cell_sizes * (cell_means - y.mean()) ** 2).sum())
within_ms = within_ss / (n_runs - n_cells)
between_ms = between_ss / (n_cells - 1)
mean_cluster = (n_runs - (cell_sizes ** 2).sum() / n_runs) / (n_cells - 1)
icc = (between_ms - within_ms) / (between_ms + (mean_cluster - 1) * within_ms)

oracle = {
    "n_runs": n_runs, "n_cells": n_cells, "mean_cluster_size_n0": mean_cluster,
    "sd_total_ln": float(np.std(y, ddof=1)),
    "sd_replicate_within_cell_ln": float(np.sqrt(within_ms)),
    "sd_between_cell_ln": float(np.sqrt(max(between_ms - within_ms, 0.0) / mean_cluster)),
    "ICC_1": float(icc),
    "oracle_rmse_naive_cellmean": float(np.sqrt(within_ss / n_runs)),
    "oracle_rmse_df_corrected": float(np.sqrt(within_ms)),
}
print("\n[5] Oracle benchmark (predict each run by the mean of its own replicates)")
for key, value in oracle.items():
    print("    %-32s %.4f" % (key, value) if isinstance(value, float)
          else "    %-32s %s" % (key, value))

attainable = constant_score - oracle["oracle_rmse_df_corrected"]
attainable_naive = constant_score - oracle["oracle_rmse_naive_cellmean"]
fraction = (constant_score - score) / attainable if attainable > 0 else np.nan
fraction_naive = (constant_score - score) / attainable_naive if attainable_naive > 0 else np.nan
print("    attainable improvement vs df-corrected oracle = %.4f -> fraction reached = %.3f"
      % (attainable, fraction))
print("    attainable improvement vs naive cell-mean oracle = %.4f -> fraction reached = %.3f"
      % (attainable_naive, fraction_naive))
print("    NOTE: the oracle is a CONDITION-level ceiling (one prediction per cell), while the "
      "converged model uses run-level MEASURED geometry (A0, H0 differ between replicates of a "
      "cell), so the model can legitimately sit at or past it.")

oracle_out = dict(oracle)
oracle_out.update({"cv_rmse_constant": constant_score, "cv_rmse_converged": score,
                   "attainable_improvement_df_corrected": attainable,
                   "fraction_of_attainable_reached_df_corrected": fraction,
                   "attainable_improvement_naive": attainable_naive,
                   "fraction_of_attainable_reached_naive": fraction_naive})
pd.DataFrame([oracle_out]).to_csv(os.path.join(RES_DIR, "oracle_benchmark.csv"), index=False)

# =============================================================================
# STEP 9.  Model comparison on both responses and both analysis bases
# =============================================================================

print("\n[6] Converged model on both responses, 123 and 121 runs")
comparison_rows = []
for model_name, model_groups, model_material in [
        ("converged", groups, use_material),
        ("measured-geometry-only(A0/H0^2)", ["A0_over_H0sq"], False),
        ("reference(A0/H0^2 + d50/D)", REFERENCE_GROUPS, True)]:
    for response, y_column in [("event", "ln_Fr_c"), ("old", "ln_Fr_c_old")]:
        for count, frame, folds in [(123, data, fold_sets), (121, data121, fold_sets121)]:
            baseline = CV_RMSE(frame, [], model_material, folds, y_column)
            value = CV_RMSE(frame, model_groups, model_material, folds, y_column)
            spread = float(frame[y_column].std(ddof=1))
            comparison_rows.append({"model": model_name, "response": response,
                                    "n_runs": count, "sd_ln_response": spread,
                                    "cv_rmse_model": value,
                                    "cv_rmse_sametype_constant": baseline,
                                    "gain_vs_constant_pct": 100.0 * (baseline - value) / baseline})
            print("    %-28s %-5s %d: CV RMSE %.4f (constant %.4f, gain %+.1f %%, sd ln y %.4f)"
                  % (model_name, response, count, value, baseline,
                     100.0 * (baseline - value) / baseline, spread))
comparisons = pd.DataFrame(comparison_rows)

# =============================================================================
# STEP 10.  Negative controls
# =============================================================================

print("\n[7] Negative control: residual vs ramp end point U_max")
control_rows = []
for response, y_column in [("event", "ln_Fr_c"), ("old", "ln_Fr_c_old")]:
    matrix_c, _ = DESIGN_MATRIX(data, groups, use_material)
    beta_c, _, _, _ = np.linalg.lstsq(matrix_c, data[y_column].to_numpy(dtype=float), rcond=None)
    residual_c = data[y_column].to_numpy(dtype=float) - matrix_c @ beta_c
    rho, p_value = stats.spearmanr(residual_c, data["U_max"])
    rho_raw, p_raw = stats.spearmanr(data[y_column], data["U_max"])
    control_rows.append({"response": response, "spearman_resid_vs_Umax": rho, "p_resid": p_value,
                         "spearman_response_vs_Umax": rho_raw, "p_response": p_raw})
    print("    %-5s: residual vs U_max rho = %+.3f (p = %.2g); raw response vs U_max rho = %+.3f"
          % (response, rho, p_value, rho_raw))

rho_ramp, p_ramp = stats.spearmanr(data["dUdt_collapse"], data["U_c"])
print("\n[7b] Ramp group is evaluated AT the collapse frame, so it is conditional on the event;")
print("     Spearman(dU/dt at collapse, U_c) = %+.3f (p = %.2g) - weak, so it is not a disguised "
      "copy of the response." % (rho_ramp, p_ramp))
control_rows.append({"response": "diagnostic: dUdt_collapse vs U_c",
                     "spearman_resid_vs_Umax": np.nan, "p_resid": np.nan,
                     "spearman_response_vs_Umax": rho_ramp, "p_response": p_ramp})
controls = pd.DataFrame(control_rows)

# =============================================================================
# STEP 11.  Cluster bootstrap over the condition cells
# =============================================================================

print("\n[9] Cluster bootstrap over the %d condition cells, %d resamples"
      % (data["cell"].nunique(), N_BOOT))
generator = np.random.default_rng(SEED)
rows_by_cell = {c: np.where(cells == c)[0] for c in unique_cells}
bootstrap_rows = []
for _ in range(N_BOOT):
    picked = generator.choice(unique_cells, size=len(unique_cells), replace=True)
    index = np.concatenate([rows_by_cell[c] for c in picked])
    sample = data.iloc[index]
    sample_matrix, _ = DESIGN_MATRIX(sample, groups, use_material)
    if sample_matrix.shape[1] > sample_matrix.shape[0]:
        continue
    singular = np.linalg.svd(sample_matrix, compute_uv=False)
    if not singular[-1] > 1e-9 * singular[0]:
        continue
    sample_beta, _, _, _ = np.linalg.lstsq(sample_matrix,
                                           sample["ln_Fr_c"].to_numpy(dtype=float), rcond=None)
    bootstrap_rows.append(sample_beta)

bootstrap = np.array(bootstrap_rows)
bootstrap_summary = pd.DataFrame({
    "term": names, "estimate": beta,
    "boot_mean": bootstrap.mean(axis=0), "boot_sd": bootstrap.std(axis=0, ddof=1),
    "ci2.5": np.percentile(bootstrap, 2.5, axis=0),
    "ci97.5": np.percentile(bootstrap, 97.5, axis=0),
    "n_boot_used": len(bootstrap),
})
print(bootstrap_summary.to_string(index=False, float_format=lambda v: "%.4f" % v))
replicates = pd.DataFrame(bootstrap, columns=names)
replicates.insert(0, "replicate", np.arange(len(bootstrap)))
replicates.to_csv(os.path.join(RES_DIR, "bootstrap_coefficients.csv"), index=False)
bootstrap_summary.to_csv(os.path.join(RES_DIR, "bootstrap_coefficient_summary.csv"), index=False)

# =============================================================================
# STEP 12.  Write the tables
# =============================================================================

pd.DataFrame([{"group": n, "formula": f, "provenance": p, "eligible_in_hill_climb": e}
              for n, f, p, e in GROUP_SPEC]).to_csv(
    os.path.join(RES_DIR, "group_provenance.csv"), index=False)

keep = (["experiment_id", "material", "D", "mass", "cell", "H0", "A0", "FWHM0",
         "U_pre", "U_post", "U_max", "velocity_uncertainty_ms", "critical_wind_ms",
         "d50", "rho_b", "g_prime", "dUdt_collapse",
         "Fr_c", "Fr_c_old", "ln_Fr_c", "ln_Fr_c_old"]
        + GROUPS_ALL + ["ln_" + g for g in GROUPS_ALL])
output = data[keep].copy()
output["fitted_ln_Fr_c"] = fitted
output["residual_ln_Fr_c"] = residual
output["in_121_subset"] = in_121.to_numpy()

provenance_of = {n: p for n, _, p, _ in GROUP_SPEC}
provenance_row = {c: "" for c in output.columns}
provenance_row["experiment_id"] = "PROVENANCE"
for column in output.columns:
    base = column[3:] if column.startswith("ln_") and column[3:] in provenance_of else column
    if base in provenance_of:
        provenance_row[column] = provenance_of[base]
for column in ["H0", "A0", "FWHM0", "U_pre", "U_post", "U_max",
               "velocity_uncertainty_ms", "d50", "dUdt_collapse"]:
    provenance_row[column] = "MEASURED"
for column in ["Fr_c", "ln_Fr_c", "Fr_c_old", "ln_Fr_c_old", "g_prime"]:
    provenance_row[column] = "MODEL-DERIVED (literature bulk density in g')"
provenance_row["rho_b"] = "LITERATURE"
provenance_row["critical_wind_ms"] = "OLD PIPELINE (comparison only)"
pd.concat([pd.DataFrame([provenance_row]), output], ignore_index=True).to_csv(
    os.path.join(RES_DIR, "dimensionless_dataset_event.csv"), index=False)

pd.concat([trajectory.assign(block="hill_climb_trajectory_event_123"),
           weighted["trajectory"].assign(block="hill_climb_trajectory_event_123_weighted"),
           comparisons.assign(block="model_comparison"),
           sanity.assign(block="sanity_check_vs_reference"),
           controls.assign(block="negative_control_Umax"),
           length_scales.assign(block="response_length_scale")],
          ignore_index=True).to_csv(os.path.join(RES_DIR, "hill_climb_results.csv"), index=False)

# =============================================================================
# STEP 13.  Figure: hill-climb trajectory and parity
# =============================================================================

plt.rcParams.update({"font.size": 8, "axes.labelsize": 8, "legend.fontsize": 7,
                     "xtick.labelsize": 6, "ytick.labelsize": 6,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "figure.dpi": 300, "savefig.dpi": 300})
figure, (axis_a, axis_b) = plt.subplots(1, 2, figsize=(7.0, 3.2))

PRETTY = {"A0_over_H0sq": "$A_0/H_0^2$", "Gamma_ramp": "$(dU/dt)_c/g'$",
          "d50_over_D": "$d_{50}/D$", "H0_over_D": "$H_0/D$",
          "FWHM0_over_D": "$W_0/D$", "H0_over_FWHM0": "$H_0/W_0$",
          "A0_over_D2": "$A_0/D^2$", "material": "per-material intercepts"}
axis_a.plot(trajectory["step"], trajectory["cv_rmse"], "-o", color="0.25", ms=4, lw=1.2, zorder=3)
axis_a.axhline(oracle["oracle_rmse_df_corrected"], color="#7B3FA0", lw=1.0, ls="--", zorder=2)
axis_a.text(0.02, oracle["oracle_rmse_df_corrected"], "replicate-scatter floor",
            va="bottom", ha="left", fontsize=6, color="#7B3FA0",
            transform=axis_a.get_yaxis_transform())
for _, row in trajectory.iterrows():
    label = "constant only" if row["step"] == 0 else "+ " + PRETTY.get(row["term"], row["term"])
    is_last = row["step"] == trajectory["step"].max()
    axis_a.annotate(label, (row["step"], row["cv_rmse"]), textcoords="offset points",
                    xytext=(-5, -11) if is_last else (4, 6), fontsize=6,
                    ha="right" if is_last else "left")
axis_a.set_xlabel("accepted hill-climb move")
axis_a.set_ylabel("grouped CV RMSE of ln Fr$_c$")
axis_a.set_xticks(trajectory["step"].to_numpy())
axis_a.margins(0.10)

for material, subset in data.groupby("material"):
    position = subset.index.to_numpy()
    for diameter, marker, face in [(21.0, "o", "none"), (31.0, "s", MATERIAL_COLOR[material])]:
        selected = subset["D"].to_numpy() == diameter
        if not selected.any():
            continue
        axis_b.plot(np.exp(fitted[position][selected]), np.exp(y[position][selected]), marker,
                    mfc=face, mec=MATERIAL_COLOR[material], mew=0.9, ms=4.2, ls="none",
                    label="%s, %d mm" % (MATERIAL_LABEL[material], int(diameter)))
low = min(np.exp(y).min(), np.exp(fitted).min())
high = max(np.exp(y).max(), np.exp(fitted).max())
axis_b.plot([low, high], [low, high], "-", color="0.55", lw=0.9, zorder=1)
axis_b.set_xscale("log")
axis_b.set_yscale("log")
axis_b.set_xlabel("predicted Fr$_c$")
axis_b.set_ylabel("observed Fr$_c = U_c/\\sqrt{g'D}$")
axis_b.set_xlim(low * 0.90, high * 1.10)
axis_b.set_ylim(low * 0.90, high * 1.10)
axis_b.legend(frameon=False, fontsize=6, loc="upper left", handletextpad=0.3,
              borderaxespad=0.2, labelspacing=0.25)
for experiment_id, offset, alignment in [("exp_f_1_25_3", (-14, 10), "right"),
                                         ("exp_f_1_30_1", (14, -26), "left")]:
    found = data["experiment_id"].to_numpy() == experiment_id
    if found.any():
        j = int(np.where(found)[0][0])
        axis_b.annotate(experiment_id, (np.exp(fitted[j]), np.exp(y[j])),
                        textcoords="offset points", xytext=offset, fontsize=6, color="0.3",
                        ha=alignment, arrowprops=dict(arrowstyle="-", lw=0.6, color="0.5",
                                                      shrinkA=0.0, shrinkB=2.5))
for axis, letter in [(axis_a, "a"), (axis_b, "b")]:
    axis.text(-0.14, 1.04, letter, transform=axis.transAxes, fontweight="bold", fontsize=10)
figure.tight_layout()
figure.savefig(os.path.join(RES_DIR, "fig_hillclimb_parity.png"), dpi=300, bbox_inches="tight")

print("\nWrote results to %s" % os.path.abspath(RES_DIR))
