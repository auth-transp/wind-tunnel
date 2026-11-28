#!/usr/bin/env python3
r"""Manuscript Equation 4: the dimensionless correlation and Figure 5.

Runs top to bottom, no classes and no function definitions. Independent of the
collapse-event scripts: it reproduces the numbers printed in the ROH 2026
manuscript, which are fitted on the 121-run cessation basis.

    python wind-tunnel/scripts/fit_froude_correlation.py

Reads  : manuscript/dimensionless_dataset_cld.csv      (geometry and critical velocity)
         manuscript/forces_bulk_density_corrected.csv  (the corrected bulk densities)
Writes : processed/froude_correlation/   (two CSV files)
         manuscript/fig5_froude.png      (unless --no-manuscript-figure is passed)
Needs  : numpy, pandas, matplotlib

WHICH FROUDE NUMBER
-------------------
The manuscript reports the STANDARD Froude number

    Fr_c = U_c,rep / sqrt(g D)

built only from measured quantities, so no assumed bulk density enters the
response. The earlier densimetric form U_c/sqrt(g' D) with
g' = g (rho_b - rho_a) / rho_a is also computed here, because several reported
diagnostics are stated on it.

The two differ by a factor sqrt(g'/g) that is CONSTANT WITHIN A MATERIAL, so the
fitted exponents are identical and only the material constants C_m change. Every
residual is the same under either definition. What does change is the apparent
coefficient of determination, because a per-material rescaling of the response
moves the between-material offsets into or out of the total variance. Both are
printed so the difference cannot be mistaken for a better fit.

WHICH BULK DENSITY
------------------
The rho_b column of dimensionless_dataset_cld.csv is OBSOLETE: it holds the
superseded set 250 / 800 / 550 kg/m3, and its Fr column was built on particle
densities. The densities used here are read from forces_bulk_density_corrected.csv
(biochar 300, flour 510, CaO 600 kg/m3), which are the LITERATURE-SELECTED values
adopted for the manuscript.

EXCLUDED RUNS
-------------
Two runs carry excluded_U_below_2ms, leaving the 121-run basis the manuscript
reports. Note that the per-frame collapse analysis shows exp_f_1_30_1 to be an
ordinary run whose 0.21 m/s entry is a smoothing artefact; that correction belongs
to the event-based analysis in hill_climb_collapse.py and is deliberately NOT
applied here, so that this script reproduces the manuscript as written.
"""

import os
import sys

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# =============================================================================
# CONFIGURATION
# =============================================================================

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
MANUSCRIPT_DIR = os.environ.get("MANUSCRIPT_DIR", os.path.join(REPO_ROOT, "manuscript"))
RES_DIR = os.environ.get("FROUDE_RES_DIR",
                         os.path.join(REPO_ROOT, "processed", "froude_correlation"))
WRITE_MANUSCRIPT_FIGURE = "--no-manuscript-figure" not in sys.argv

RHO_A = 1.20
G = 9.80665

# Fixed in the manuscript; this script checks them rather than refitting freely.
SHAPE_EXPONENT_REPORTED = 0.345
SIZE_EXPONENT_REPORTED = 0.225

MATERIAL_COLOUR = {"Biochar": "#1f77b4", "Plain Flour": "#ff7f0e", "CaO": "#7B3FA0"}
MATERIAL_LABEL = {"Biochar": "biochar", "Plain Flour": "wheat flour", "CaO": "CaO"}

os.makedirs(RES_DIR, exist_ok=True)

# =============================================================================
# STEP 1.  Load the geometry table and attach the corrected bulk densities
# =============================================================================

geometry = pd.read_csv(os.path.join(MANUSCRIPT_DIR, "dimensionless_dataset_cld.csv"))
forces = pd.read_csv(os.path.join(MANUSCRIPT_DIR, "forces_bulk_density_corrected.csv"))

data = geometry.merge(forces[["experiment_id", "rho_bulk_used_kg_m3"]], on="experiment_id")
data = data[data["excluded_U_below_2ms"] != True].reset_index(drop=True)

data["D_m"] = data["pipe_outer_diameter_used_mm"] / 1000.0
data["H0_m"] = data["initial_max_height_mm"] / 1000.0
data["A0_m2"] = data["initial_area_mm2"] / 1e6
data["g_prime"] = G * (data["rho_bulk_used_kg_m3"] - RHO_A) / RHO_A

data["Fr_standard"] = data["critical_wind_ms"] / np.sqrt(G * data["D_m"])
data["Fr_densimetric"] = data["critical_wind_ms"] / np.sqrt(data["g_prime"] * data["D_m"])
data["shape_group"] = data["A0_m2"] / data["H0_m"] ** 2        # S0 / H0^2, measured
data["size_group"] = data["d50"] / data["D_m"]                 # d50 / D, measured

print("Analysis basis: %d runs, %d condition cells, bulk densities %s"
      % (len(data), data["cell"].nunique(),
         data.groupby("material")["rho_bulk_used_kg_m3"].first().to_dict()))

# =============================================================================
# STEP 2.  Pooled replicate scatter over the condition cells
# =============================================================================
# This is invariant to the choice of Froude definition, because a per-material
# rescaling cannot change the spread inside one condition cell.

log_response = np.log(data["Fr_standard"].to_numpy(dtype=float))
sizes = data.groupby("cell").size()
repeated = sizes[sizes >= 2].index
cell_variance = (pd.DataFrame({"cell": data["cell"], "y": log_response})
                 .groupby("cell")["y"].var(ddof=1).loc[repeated])
sd_replicate = float(np.sqrt(np.average(cell_variance, weights=sizes.loc[repeated] - 1)))
print("Replicate sd of the log response: %.4f over %d cells with repeats"
      % (sd_replicate, len(repeated)))

# =============================================================================
# STEP 3.  Fit Equation 4 under both Froude definitions
# =============================================================================
# ln Fr = ln C_m + a ln(S0/H0^2) + b ln(d50/D), with one constant per material.

design = pd.get_dummies(data["material"], prefix="m").astype(float)
material_columns = list(design.columns)
design["ln_shape"] = np.log(data["shape_group"].to_numpy(dtype=float))
design["ln_size"] = np.log(data["size_group"].to_numpy(dtype=float))
matrix = design.to_numpy(dtype=float)
column_names = list(design.columns)

summary_rows = []
fitted_standard = None
for label, column in [("standard  U/sqrt(gD)", "Fr_standard"),
                      ("densimetric  U/sqrt(g'D)", "Fr_densimetric")]:
    y = np.log(data[column].to_numpy(dtype=float))
    beta, _, _, _ = np.linalg.lstsq(matrix, y, rcond=None)
    prediction = matrix @ beta
    residual = y - prediction
    if column == "Fr_standard":
        fitted_standard = np.exp(prediction)

    n_runs, n_parameters = matrix.shape
    sd_total = float(np.std(y, ddof=1))
    sd_residual = float(np.sqrt(residual @ residual / (n_runs - n_parameters)))
    sd_prediction = float(np.std(prediction, ddof=1))
    attainable_r2 = 1.0 - sd_replicate ** 2 / sd_total ** 2
    attainable_sd = float(np.sqrt(max(sd_total ** 2 - sd_replicate ** 2, 0.0)))
    model_r2 = float(1.0 - np.sum(residual ** 2) / np.sum((y - y.mean()) ** 2))
    ratio = np.exp(residual)

    constants = {name.replace("m_", ""): float(np.exp(beta[column_names.index(name)]))
                 for name in material_columns}

    print("\n%s" % label)
    print("  Fr range %.3f to %.3f, median %.3f"
          % (data[column].min(), data[column].max(), data[column].median()))
    print("  C_m: %s" % {k: round(v, 3) for k, v in constants.items()})
    print("  exponents: shape %.3f (reported %.3f), size %.3f (reported %.3f)"
          % (beta[column_names.index("ln_shape")], SHAPE_EXPONENT_REPORTED,
             beta[column_names.index("ln_size")], SIZE_EXPONENT_REPORTED))
    print("  sd of ln Fr: total %.4f, replicate %.4f, residual %.4f (on %d df)"
          % (sd_total, sd_replicate, sd_residual, n_runs - n_parameters))
    print("  attainable R2 %.3f, model R2 %.3f, share of ceiling %.2f"
          % (attainable_r2, model_r2, model_r2 / attainable_r2))
    print("  sd of predictions %.4f against an attainable %.4f, share %.2f"
          % (sd_prediction, attainable_sd, sd_prediction / attainable_sd))
    print("  observed/predicted: median %.3f, IQR %.3f to %.3f, 90%% within a factor of %.3f"
          % (np.median(ratio), np.quantile(ratio, 0.25), np.quantile(ratio, 0.75),
             float(np.exp(np.quantile(np.abs(residual), 0.90)))))

    row = {"definition": label,
           "fr_min": data[column].min(), "fr_max": data[column].max(),
           "fr_median": data[column].median(),
           "exponent_shape": beta[column_names.index("ln_shape")],
           "exponent_size": beta[column_names.index("ln_size")],
           "sd_total_ln": sd_total, "sd_replicate_ln": sd_replicate,
           "sd_residual_ln_df_corrected": sd_residual,
           "sd_prediction_ln": sd_prediction, "attainable_sd_ln": attainable_sd,
           "attainable_r2": attainable_r2, "model_r2": model_r2,
           "share_of_ceiling": model_r2 / attainable_r2,
           "median_obs_over_pred": float(np.median(ratio)),
           "factor_90pct": float(np.exp(np.quantile(np.abs(residual), 0.90)))}
    for material, value in constants.items():
        row["C_m[%s]" % material] = value
    summary_rows.append(row)

pd.DataFrame(summary_rows).to_csv(
    os.path.join(RES_DIR, "froude_correlation_summary.csv"), index=False)

data["Fr_standard_predicted"] = fitted_standard
data[["experiment_id", "material", "pipe_outer_diameter_used_mm", "critical_wind_ms",
      "rho_bulk_used_kg_m3", "initial_max_height_mm", "initial_area_mm2", "d50",
      "shape_group", "size_group", "Fr_standard", "Fr_densimetric",
      "Fr_standard_predicted"]].to_csv(
    os.path.join(RES_DIR, "froude_correlation_runs.csv"), index=False)

# =============================================================================
# STEP 4.  Figure 5: observed against predicted, with the replicate band
# =============================================================================
# The shaded band is the 95 per cent interval of the scatter between repeats of
# one loading condition. It is the precision no correlation can improve upon.

band = float(np.exp(1.96 * sd_replicate))
inside = float(((data["Fr_standard"] / data["Fr_standard_predicted"] < band)
                & (data["Fr_standard"] / data["Fr_standard_predicted"] > 1.0 / band)).mean())
print("\nReplicate band factor %.3f, containing %.1f%% of the runs" % (band, 100 * inside))

plt.rcParams.update({"font.size": 8, "axes.labelsize": 8, "legend.fontsize": 6,
                     "xtick.labelsize": 7, "ytick.labelsize": 7,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "xtick.direction": "out", "ytick.direction": "out", "savefig.dpi": 300})
figure, axis = plt.subplots(figsize=(3.6, 3.4))

low = min(data["Fr_standard"].min(), data["Fr_standard_predicted"].min()) * 0.93
high = max(data["Fr_standard"].max(), data["Fr_standard_predicted"].max()) * 1.07
spine = np.linspace(low, high, 50)
axis.fill_between(spine, spine / band, spine * band, color="0.85", zorder=0, lw=0)
axis.plot([low, high], [low, high], color="0.35", lw=0.9, zorder=1)

for material, subset in data.groupby("material"):
    for diameter, rows in subset.groupby("pipe_outer_diameter_used_mm"):
        axis.scatter(rows["Fr_standard_predicted"], rows["Fr_standard"], s=24,
                     marker="s" if diameter == 31 else "o",
                     facecolors=MATERIAL_COLOUR[material] if diameter == 31 else "none",
                     edgecolors=MATERIAL_COLOUR[material], lw=0.9, zorder=2)

axis.set_xlim(low, high)
axis.set_ylim(low, high)
axis.set_aspect("equal")
axis.set_xlabel("predicted $Fr_c = U_{c,rep}/\\sqrt{gD}$")
axis.set_ylabel("observed $Fr_c$")
for material in MATERIAL_COLOUR:
    axis.plot([], [], "o", color=MATERIAL_COLOUR[material], label=MATERIAL_LABEL[material])
axis.plot([], [], "o", mfc="none", mec="0.35", label="21 mm")
axis.plot([], [], "s", color="0.35", label="31 mm")
axis.legend(frameon=False, loc="upper left", handletextpad=0.3, borderpad=0.2)
figure.tight_layout()

figure.savefig(os.path.join(RES_DIR, "fig5_froude.png"))
if WRITE_MANUSCRIPT_FIGURE:
    figure.savefig(os.path.join(MANUSCRIPT_DIR, "fig5_froude.png"))
    print("Figure written to %s and %s"
          % (RES_DIR, os.path.join(MANUSCRIPT_DIR, "fig5_froude.png")))
else:
    print("Figure written to %s" % RES_DIR)
print("Tables written to %s" % RES_DIR)
