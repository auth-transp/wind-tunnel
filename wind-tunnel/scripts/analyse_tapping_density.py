#!/usr/bin/env python3
r"""Measured bulk densities from the tapping campaign, and what they change.

Runs top to bottom, no classes and no function definitions.

    python wind-tunnel/scripts/analyse_tapping_density.py

Reads  : excels/tapping_.xlsx                          (the tapping campaign)
         manuscript/dimensionless_dataset_cld.csv      (geometry, critical velocity)
         manuscript/forces_bulk_density_corrected.csv  (literature-selected densities)
Writes : processed/tapping/   (three CSV files)
Needs  : numpy, pandas, openpyxl

WHY IT MATTERS
--------------
Every force in this study scaled with a bulk density that was selected from the
literature rather than measured: biochar 300, wheat flour 510, CaO 600 kg/m3. The
manuscript's own conclusions call for poured and tapped densities per batch. This
script reads those measurements and reports the consequences.

WHICH DENSITY APPLIES
---------------------
The deposit is funnel-poured onto the pipe crown and is never tapped, so the
relevant quantity is the AERATED (poured) density rho_A. The tapped density rho_T
and the derived Hausner ratio and Carr index describe compressibility, not the
state of the deposit, and are reported here as material descriptors only.

TWO CAVEATS ON THE TAPPED QUANTITIES
------------------------------------
1.  rho_T has not converged. Between the two highest tap counts it still rises by
    2.6 per cent for biochar and 2.0 per cent for CaO, and the flour series is
    still climbing at 70 taps. The standard protocols (USP <616>, ASTM D7481) use
    500 to 1250 taps, so rho_T here is a lower bound and HR and CI are
    under-estimates.
2.  The tap counts are not balanced across materials: flour was mostly tapped 70
    times, biochar 60 to 90 and CaO 60 to 80, while HR varies strongly with tap
    count (biochar 1.35 at 60 taps against 1.59 at 90). Pooled per-material HR
    means are therefore confounded with tap count and are NOT comparable across
    materials as they stand.

rho_A carries neither caveat: it is read before any tapping.
"""

import os

import numpy as np
import pandas as pd
from scipy import stats

# =============================================================================
# CONFIGURATION
# =============================================================================

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
TAPPING_XLSX = os.environ.get("TAPPING_XLSX", os.path.join(REPO_ROOT, "excels", "tapping_.xlsx"))
MANUSCRIPT_DIR = os.environ.get("MANUSCRIPT_DIR", os.path.join(REPO_ROOT, "manuscript"))
RES_DIR = os.environ.get("TAPPING_RES_DIR", os.path.join(REPO_ROOT, "processed", "tapping"))

N_BOOTSTRAP = 2000
BOOTSTRAP_SEED = 20260128

RHO_A_AIR = 1.20
C_D = 1.20
G = 9.80665

# The literature-selected values these measurements replace.
ASSUMED_BULK = {"BIOCHAR": 300.0, "CAO": 600.0, "FLOUR": 510.0}
# Workbook powder names mapped onto the experiment material names.
TO_EXPERIMENT_NAME = {"BIOCHAR": "Biochar", "CAO": "CaO", "FLOUR": "Plain Flour"}
MATERIALS = ["BIOCHAR", "CAO", "FLOUR"]

os.makedirs(RES_DIR, exist_ok=True)

# =============================================================================
# STEP 1.  Read the tapping workbook
# =============================================================================
# The 'all data' sheet carries one row per charge, with summary blocks appended
# below the data that must be filtered out. The 'exp' sheet is the tap-count
# sweep used to check convergence.

all_data = pd.read_excel(TAPPING_XLSX, sheet_name="all data", header=0)
sweep = pd.read_excel(TAPPING_XLSX, sheet_name="exp", header=0)
all_data.columns = [str(c).strip() for c in all_data.columns]
sweep.columns = [str(c).strip() for c in sweep.columns]

all_data = all_data[all_data["Powder Type"].astype(str).str.upper().isin(MATERIALS)].copy()
sweep = sweep[sweep["Powder Type"].astype(str).str.upper().isin(MATERIALS)].copy()
all_data["Powder Type"] = all_data["Powder Type"].str.upper()
sweep["Powder Type"] = sweep["Powder Type"].str.upper()
for column in ["Mass (g)", "Taps", "Initial Vol V0 (mL)", "Final Vol Vf (mL)",
               "rho_A (kg/m3)", "rho_T (kg/m3)", "HR", "CI (%)"]:
    if column in all_data.columns:
        all_data[column] = pd.to_numeric(all_data[column], errors="coerce")
    if column in sweep.columns:
        sweep[column] = pd.to_numeric(sweep[column], errors="coerce")

print("Tapping campaign: %d charges in 'all data', %d rows in the tap sweep"
      % (len(all_data), len(sweep)))

# =============================================================================
# STEP 2.  Measured densities per material
# =============================================================================

summary = all_data.groupby("Powder Type").agg(
    n=("rho_A (kg/m3)", "size"),
    rho_A_mean=("rho_A (kg/m3)", "mean"), rho_A_sd=("rho_A (kg/m3)", "std"),
    rho_A_min=("rho_A (kg/m3)", "min"), rho_A_max=("rho_A (kg/m3)", "max"),
    rho_T_mean=("rho_T (kg/m3)", "mean"), rho_T_sd=("rho_T (kg/m3)", "std"),
    HR_mean=("HR", "mean"), CI_mean=("CI (%)", "mean"),
    taps_min=("Taps", "min"), taps_max=("Taps", "max"))
summary["assumed_bulk_kg_m3"] = [ASSUMED_BULK[m] for m in summary.index]
summary["measured_over_assumed"] = summary["rho_A_mean"] / summary["assumed_bulk_kg_m3"]
summary.to_csv(os.path.join(RES_DIR, "measured_bulk_density.csv"))

print("\nAerated (poured) density, the quantity that applies to the deposit:")
for material, row in summary.iterrows():
    print("  %-8s measured %6.1f +/- %4.1f kg/m3 (n=%2d)   assumed %3.0f   ratio %.3f (%+.1f %%)"
          % (material, row["rho_A_mean"], row["rho_A_sd"], row["n"],
             row["assumed_bulk_kg_m3"], row["measured_over_assumed"],
             100 * (row["measured_over_assumed"] - 1)))
print("\nTapped density and compressibility (see the caveats in the docstring):")
for material, row in summary.iterrows():
    print("  %-8s rho_T %6.1f +/- %4.1f kg/m3, HR %.3f, CI %.1f %%, taps %d to %d"
          % (material, row["rho_T_mean"], row["rho_T_sd"], row["HR_mean"],
             row["CI_mean"], row["taps_min"], row["taps_max"]))

# =============================================================================
# STEP 3.  Convergence of the tapped density, and the tap-count confound
# =============================================================================

convergence_rows = []
for material in MATERIALS:
    by_taps = (sweep[sweep["Powder Type"] == material]
               .groupby("Taps")["rho_T (kg/m3)"].median())
    if len(by_taps) >= 2:
        change = 100.0 * (by_taps.iloc[-1] / by_taps.iloc[-2] - 1.0)
        convergence_rows.append({"material": material,
                                 "taps_second_highest": int(by_taps.index[-2]),
                                 "taps_highest": int(by_taps.index[-1]),
                                 "rho_T_second_highest": by_taps.iloc[-2],
                                 "rho_T_highest": by_taps.iloc[-1],
                                 "pct_change_over_last_step": change})
        print("\n  %-8s rho_T %.0f -> %.0f kg/m3 between %d and %d taps (%+.1f %%), not converged"
              % (material, by_taps.iloc[-2], by_taps.iloc[-1],
                 by_taps.index[-2], by_taps.index[-1], change))
pd.DataFrame(convergence_rows).to_csv(
    os.path.join(RES_DIR, "tapped_density_convergence.csv"), index=False)

print("\nHausner ratio by tap count (mean), showing the cross-material confound:")
print(all_data.pivot_table(index="Taps", columns="Powder Type",
                           values="HR", aggfunc="mean").round(3).to_string())

# =============================================================================
# STEP 4.  Refit the interface criterion on both density sets
# =============================================================================
# Criterion per unit pipe length: f_D = c_w b + mu_w f_W, with
# f_D = 0.5 rho_air C_D U^2 H0, f_W = rho_bulk g S0, and the contact arc
# b = 2 R asin(a/R) with a = FWHM/2 capped at 0.995 R. Fitted in velocity units
# by projected Gauss-Newton with both coefficients held non-negative.

geometry = pd.read_csv(os.path.join(MANUSCRIPT_DIR, "dimensionless_dataset_cld.csv"))
forces = pd.read_csv(os.path.join(MANUSCRIPT_DIR, "forces_bulk_density_corrected.csv"))
runs = geometry.merge(forces[["experiment_id", "rho_bulk_used_kg_m3"]], on="experiment_id")
runs = runs[runs["excluded_U_below_2ms"] != True].reset_index(drop=True)

measured_by_experiment_name = {TO_EXPERIMENT_NAME[m]: summary.loc[m, "rho_A_mean"]
                               for m in MATERIALS}
runs["rho_literature"] = runs["rho_bulk_used_kg_m3"]
runs["rho_measured"] = runs["material"].map(measured_by_experiment_name)
runs["R_m"] = runs["pipe_outer_diameter_used_mm"] / 2000.0
runs["half_chord"] = np.minimum(runs["initial_fwhm_mm"] / 2000.0, 0.995 * runs["R_m"])
runs["arc_b"] = 2 * runs["R_m"] * np.arcsin(runs["half_chord"] / runs["R_m"])
runs["H0_m"] = runs["initial_max_height_mm"] / 1000.0
runs["S0_m2"] = runs["initial_area_mm2"] / 1e6

velocity = runs["critical_wind_ms"].to_numpy(dtype=float)
drag_scale = (0.5 * RHO_A_AIR * C_D * runs["H0_m"]).to_numpy(dtype=float)

criterion_rows = []
for label, density_column in [("literature-selected", "rho_literature"),
                              ("measured aerated", "rho_measured")]:
    density = runs[density_column].to_numpy(dtype=float)

    # --- common coefficients: one c_w and one mu_w for all three powders -----
    predictors = np.column_stack([runs["arc_b"].to_numpy(dtype=float),
                                  density * G * runs["S0_m2"].to_numpy(dtype=float)])
    scaled = predictors / drag_scale[:, None]
    theta = np.maximum(np.linalg.lstsq(scaled, velocity ** 2, rcond=None)[0], 1e-12)
    for _ in range(200):
        prediction = np.sqrt(np.maximum(scaled @ theta, 1e-12))
        residual = velocity - prediction
        jacobian = scaled / (2 * prediction[:, None])
        direction = np.linalg.lstsq(jacobian, residual, rcond=None)[0]
        stride = 1.0
        current = float(residual @ residual)
        while stride > 1e-10:
            trial = np.maximum(theta + stride * direction, 0.0)
            if float(np.sum((velocity - np.sqrt(np.maximum(scaled @ trial, 0))) ** 2)) < current:
                break
            stride /= 2
        if stride <= 1e-10 or np.max(np.abs(trial - theta)) < 1e-12:
            break
        theta = trial
    prediction = np.sqrt(np.maximum(scaled @ theta, 0))
    residual = velocity - prediction
    common_r2 = float(1 - np.sum(residual ** 2) / np.sum((velocity - velocity.mean()) ** 2))
    common_rmse = float(np.sqrt(np.mean(residual ** 2)))

    # --- material-specific friction, shared adhesion --------------------------
    columns = [runs["arc_b"].to_numpy(dtype=float)]
    for name in ["Biochar", "Plain Flour", "CaO"]:
        selector = (runs["material"] == name).to_numpy().astype(float)
        columns.append(density * G * runs["S0_m2"].to_numpy(dtype=float) * selector)
    scaled_specific = np.column_stack(columns) / drag_scale[:, None]
    theta_specific = np.maximum(
        np.linalg.lstsq(scaled_specific, velocity ** 2, rcond=None)[0], 0.0)
    prediction_specific = np.sqrt(np.maximum(scaled_specific @ theta_specific, 0))
    residual_specific = velocity - prediction_specific
    specific_r2 = float(1 - np.sum(residual_specific ** 2)
                        / np.sum((velocity - velocity.mean()) ** 2))

    spearman = stats.spearmanr(density, velocity).statistic
    criterion_rows.append({
        "density_set": label,
        "c_w_Pa": theta[0], "mu_w": theta[1],
        "wall_friction_angle_deg": float(np.degrees(np.arctan(theta[1]))),
        "common_in_sample_r2": common_r2, "common_rmse_ms": common_rmse,
        "material_specific_r2": specific_r2,
        "mu_w_biochar": theta_specific[1], "mu_w_flour": theta_specific[2],
        "mu_w_cao": theta_specific[3],
        "spearman_density_vs_velocity": float(spearman),
    })
    print("\n%s densities" % label)
    print("  common coefficients : c_w %.3f Pa, mu_w %.4f (%.1f deg), R2 %.3f, RMSE %.3f m/s"
          % (theta[0], theta[1], np.degrees(np.arctan(theta[1])), common_r2, common_rmse))
    print("  material-specific   : mu_w biochar %.3f, flour %.3f, CaO %.3f, R2 %.3f"
          % (theta_specific[1], theta_specific[2], theta_specific[3], specific_r2))
    print("  Spearman(density, critical velocity) = %+.3f" % spearman)

pd.DataFrame(criterion_rows).to_csv(
    os.path.join(RES_DIR, "interface_criterion_density_comparison.csv"), index=False)

# =============================================================================
# STEP 5.  Why the common-coefficient fit moves
# =============================================================================

print("\nMaterial ordering, which is what a single friction coefficient must reproduce:")
order = []
for workbook_name in MATERIALS:
    experiment_name = TO_EXPERIMENT_NAME[workbook_name]
    subset = runs[runs["material"] == experiment_name]
    order.append((experiment_name, float(subset["critical_wind_ms"].median()),
                  float(subset["rho_literature"].iloc[0]),
                  float(measured_by_experiment_name[experiment_name])))
for name, u_median, literature, measured in sorted(order, key=lambda r: -r[1]):
    print("  %-12s U_c median %.2f m/s | literature %3.0f | measured %5.1f kg/m3"
          % (name, u_median, literature, measured))
print("  The literature set ranks the powders in the same order as the critical velocity,")
print("  so weight alone could reproduce that ranking. The measured set does not, so the")
print("  ranking has to be carried by a per-material coefficient instead.")

# =============================================================================
# STEP 6.  The adopted model: shared adhesion with a friction coefficient per powder
# =============================================================================
# Leave-one-loading-condition-out validation over the 42 conditions, then a
# cluster bootstrap over the same conditions. This is the fit reported in
# Section 3.3 of the manuscript.

runs["loading_condition"] = (runs["material"] + "_"
                             + runs["pipe_outer_diameter_used_mm"].astype(int).astype(str)
                             + "_" + runs["initial_mass_nominal_g"].astype(int).astype(str))
conditions = runs["loading_condition"].to_numpy()
density = runs["rho_measured"].to_numpy(dtype=float)

columns = [runs["arc_b"].to_numpy(dtype=float)]
for name in ["Biochar", "Plain Flour", "CaO"]:
    selector = (runs["material"] == name).to_numpy().astype(float)
    columns.append(density * G * runs["S0_m2"].to_numpy(dtype=float) * selector)
adopted = np.column_stack(columns) / drag_scale[:, None]

held_out = np.empty(len(velocity))
for condition in np.unique(conditions):
    test = conditions == condition
    train_theta = np.maximum(
        np.linalg.lstsq(adopted[~test], velocity[~test] ** 2, rcond=None)[0], 1e-12)
    for _ in range(200):
        train_prediction = np.sqrt(np.maximum(adopted[~test] @ train_theta, 1e-12))
        train_residual = velocity[~test] - train_prediction
        direction = np.linalg.lstsq(adopted[~test] / (2 * train_prediction[:, None]),
                                    train_residual, rcond=None)[0]
        stride = 1.0
        current = float(train_residual @ train_residual)
        while stride > 1e-10:
            trial = np.maximum(train_theta + stride * direction, 0.0)
            if float(np.sum((velocity[~test]
                             - np.sqrt(np.maximum(adopted[~test] @ trial, 0))) ** 2)) < current:
                break
            stride /= 2
        if stride <= 1e-10 or np.max(np.abs(trial - train_theta)) < 1e-12:
            break
        train_theta = trial
    held_out[test] = np.sqrt(np.maximum(adopted[test] @ train_theta, 0))

held_out_residual = velocity - held_out
held_out_r2 = float(1 - np.sum(held_out_residual ** 2)
                    / np.sum((velocity - velocity.mean()) ** 2))
held_out_rmse = float(np.sqrt(np.mean(held_out_residual ** 2)))

theta_full = np.maximum(np.linalg.lstsq(adopted, velocity ** 2, rcond=None)[0], 1e-12)
for _ in range(200):
    prediction = np.sqrt(np.maximum(adopted @ theta_full, 1e-12))
    residual = velocity - prediction
    direction = np.linalg.lstsq(adopted / (2 * prediction[:, None]), residual, rcond=None)[0]
    stride = 1.0
    current = float(residual @ residual)
    while stride > 1e-10:
        trial = np.maximum(theta_full + stride * direction, 0.0)
        if float(np.sum((velocity - np.sqrt(np.maximum(adopted @ trial, 0))) ** 2)) < current:
            break
        stride /= 2
    if stride <= 1e-10 or np.max(np.abs(trial - theta_full)) < 1e-12:
        break
    theta_full = trial
in_sample = velocity - np.sqrt(np.maximum(adopted @ theta_full, 0))

print("\nAdopted model: shared c_w with a friction coefficient per powder")
print("  c_w = %.3f Pa" % theta_full[0])
for name, value in zip(["Biochar", "Plain Flour", "CaO"], theta_full[1:]):
    print("  mu_w[%-12s] = %.4f  (wall-friction angle %.1f deg)"
          % (name, value, np.degrees(np.arctan(value))))
print("  in-sample R2 %.3f, RMSE %.3f m/s | held-out R2 %.3f, RMSE %.3f m/s"
      % (1 - np.sum(in_sample ** 2) / np.sum((velocity - velocity.mean()) ** 2),
         np.sqrt(np.mean(in_sample ** 2)), held_out_r2, held_out_rmse))

generator = np.random.default_rng(BOOTSTRAP_SEED)
unique_conditions = np.unique(conditions)
rows_by_condition = {c: np.where(conditions == c)[0] for c in unique_conditions}
bootstrap = []
for _ in range(N_BOOTSTRAP):
    picked = generator.choice(unique_conditions, size=len(unique_conditions), replace=True)
    index = np.concatenate([rows_by_condition[c] for c in picked])
    sample_theta = np.maximum(
        np.linalg.lstsq(adopted[index], velocity[index] ** 2, rcond=None)[0], 1e-12)
    for _ in range(200):
        sample_prediction = np.sqrt(np.maximum(adopted[index] @ sample_theta, 1e-12))
        sample_residual = velocity[index] - sample_prediction
        direction = np.linalg.lstsq(adopted[index] / (2 * sample_prediction[:, None]),
                                    sample_residual, rcond=None)[0]
        stride = 1.0
        current = float(sample_residual @ sample_residual)
        while stride > 1e-10:
            trial = np.maximum(sample_theta + stride * direction, 0.0)
            if float(np.sum((velocity[index]
                             - np.sqrt(np.maximum(adopted[index] @ trial, 0))) ** 2)) < current:
                break
            stride /= 2
        if stride <= 1e-10 or np.max(np.abs(trial - sample_theta)) < 1e-12:
            break
        sample_theta = trial
    bootstrap.append(sample_theta)
bootstrap = np.array(bootstrap)

print("\nCluster bootstrap over the %d loading conditions, %d resamples"
      % (len(unique_conditions), N_BOOTSTRAP))
interval_rows = []
for name, position in zip(["c_w (Pa)", "mu_w Biochar", "mu_w Plain Flour", "mu_w CaO"],
                          range(bootstrap.shape[1])):
    low, high = np.percentile(bootstrap[:, position], [2.5, 97.5])
    interval_rows.append({"term": name, "estimate": theta_full[position],
                          "ci2.5": low, "ci97.5": high})
    print("  %-18s %.4f  95%% CI [%.4f, %.4f]" % (name, theta_full[position], low, high))
pd.DataFrame(interval_rows).to_csv(
    os.path.join(RES_DIR, "adopted_model_bootstrap.csv"), index=False)
pd.DataFrame([{"in_sample_r2": 1 - np.sum(in_sample ** 2)
               / np.sum((velocity - velocity.mean()) ** 2),
               "in_sample_rmse_ms": float(np.sqrt(np.mean(in_sample ** 2))),
               "heldout_r2": held_out_r2, "heldout_rmse_ms": held_out_rmse,
               "c_w_Pa": theta_full[0], "mu_w_biochar": theta_full[1],
               "mu_w_flour": theta_full[2], "mu_w_cao": theta_full[3]}]).to_csv(
    os.path.join(RES_DIR, "adopted_model_performance.csv"), index=False)

print("\nWrote tables to %s" % RES_DIR)
