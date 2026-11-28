#!/usr/bin/env python3
r"""STEP 1 of the collapse analysis: find the collapse event in every run.

Runs top to bottom, no classes and no function definitions. Edit the CONFIGURATION
block below, or set the environment variables named there, then run:

    python wind-tunnel/scripts/extract_collapse_events.py

Reads  : processed/summary_results_extracted/results_exp_*/<method>/summary_results_exp_*.csv
Writes : processed/collapse_events/   (six CSV files and one PNG)
Needs  : numpy, pandas, matplotlib

WHY THIS SCRIPT EXISTS
----------------------
process_dust_pile_from_geometry.py writes two height series per frame:

  raw_max_height_mm  the outline height measured in that frame
  max_height_mm      the same series after a rolling median of width 5
                     (HEIGHT_SMOOTH_ROLLING_MEDIAN_WINDOW) followed by isotonic
                     non-increasing regression and np.minimum.accumulate
                     (HEIGHT_SMOOTH_ENFORCE_NONINCREASING)

The deposit does not erode progressively. In 111 of the 123 runs more than
80 per cent of the total height loss happens in ONE frame-to-frame step, and the
median run has exactly one drop above 2 per cent of the initial height. When that
step falls in the last frames of a run, a width-5 rolling median erases it. In 13
of 123 runs the smoothed series then misses more than 20 per cent of the height
loss actually observed.

The worst case is exp_f_1_30_1. Its smoothed height falls once, by 0.139 mm at
U = 0.207 m/s, and never again, so the master table reported a critical velocity of
0.207 m/s. The raw series shows the deposit holding at 99 per cent of its initial
height until U = 5.40 m/s and collapsing to 12.6 per cent at U = 6.98 m/s. That run
had been excluded from earlier analysis as an outlier. It is an ordinary run.

This script therefore locates the collapse on the UNSMOOTHED height.

PROVENANCE OF THE CONSTANTS
---------------------------
  RHO_A   = 1.20     kg/m3    air density, as in compute_pile_forces_angle_based.py
  GRAVITY = 9.80665  m/s2     standard gravity, as in the same script
  D50     = 57.04 um flour, 35.83 um biochar, 12.92 um CaO
                              MEASURED by laser diffraction at CERTH
  RHO_BULK= 510 flour, 300 biochar, 600 CaO  kg/m3
                              LITERATURE-SELECTED bulk densities. These are NOT
                              the values hard-coded in
                              compute_pile_forces_angle_based.py, which are
                              particle densities (1470 / 1550 / 3340) and
                              over-estimate the bulk density about threefold,
                              differently for each powder.
"""

import os
import glob

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# =============================================================================
# CONFIGURATION  (edit here, or set the environment variables)
# =============================================================================

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

INPUT_DIR = os.environ.get("COLLAPSE_INPUT_DIR",
                           os.path.join(REPO_ROOT, "processed", "summary_results_extracted"))
OUTPUT_DIR = os.environ.get("COLLAPSE_OUTPUT_DIR",
                            os.path.join(REPO_ROOT, "processed", "collapse_events"))
SUMMARY_CSV = os.environ.get("COLLAPSE_SUMMARY_CSV",
                             os.path.join(REPO_ROOT, "excels", "results_summary_ALL_kk.csv"))

METHOD_DIR = "method_canny_outermost_column_INTENSITYRISE_STRICT_TEMPORAL_LOCK_NO_REFRESH"

RHO_A = 1.20
GRAVITY = 9.80665
D50_M = {"biochar": 35.83e-6, "cao": 12.92e-6, "flour": 57.04e-6}
RHO_BULK = {"biochar": 300.0, "cao": 600.0, "flour": 510.0}

BASELINE_WIND_MS = 1.0     # frames below this wind speed define the quiescent baseline
EVENT_DROP_FRACTION = 0.02 # a drop this large counts as a distinct failure event
N_CV_FOLDS = 6
CV_SEED = 0

MATERIAL_LABEL = {"biochar": "biochar", "flour": "wheat flour", "cao": "CaO"}
MATERIAL_COLOUR = {"biochar": "#1f77b4", "flour": "#ff7f0e", "cao": "#7B3FA0"}

PERFRAME_COLUMNS = [
    "experiment_id", "frame", "time_sec", "wind_hz", "wind_ms",
    "raw_max_height_mm", "max_height_mm", "area_mm2", "fwhm_mm", "full_width_mm",
    "angle_left_deg", "angle_right_deg", "angle_mean_deg", "asymmetry_fixed_center",
    "left_width_from_fixed_center_px", "right_width_from_fixed_center_px",
    "temporal_action", "temporal_image_change_vs_prev", "temporal_binary_change_vs_prev",
    "temporal_local_binary_change_vs_prev", "temporal_corr_vs_prev",
    "temporal_local_corr_vs_prev", "temporal_profile_jump_px",
    "material_resolved", "pipe_outer_diameter_used_mm",
    "initial_mass_g_from_id", "repeat_no_from_id",
]

os.makedirs(OUTPUT_DIR, exist_ok=True)

# =============================================================================
# STEP 1.  Load every per-frame summary into one table
# =============================================================================

paths = sorted(glob.glob(os.path.join(INPUT_DIR, "*", METHOD_DIR, "summary_results_exp_*.csv")))
if not paths:
    paths = sorted(glob.glob(os.path.join(INPUT_DIR, "**", "summary_results_exp_*.csv"),
                             recursive=True))
if not paths:
    raise SystemExit("No summary_results_exp_*.csv found under " + INPUT_DIR)

tables = []
for path in paths:
    one = pd.read_csv(path)
    one["source_file"] = path
    tables.append(one)

frames = pd.concat(tables, ignore_index=True)
frames = frames.sort_values(["experiment_id", "frame"]).reset_index(drop=True)

print("Loaded %d frames from %d experiments under %s"
      % (len(frames), frames["experiment_id"].nunique(), INPUT_DIR))

# =============================================================================
# STEP 2.  Find the collapse event in each run
# =============================================================================
# The collapse is the largest single frame-to-frame decrease of the unsmoothed
# height. The frame AT the collapse is the first frame showing the reduced
# deposit, so its wind speed is the velocity at which the deposit failed.

records = []
for experiment_id, run in frames.groupby("experiment_id"):
    run = run.sort_values("frame").reset_index(drop=True)

    wind = run["wind_ms"].to_numpy(dtype=float)
    time = run["time_sec"].to_numpy(dtype=float)
    height = run["raw_max_height_mm"].to_numpy(dtype=float)
    smoothed = pd.to_numeric(run["max_height_mm"], errors="coerce").to_numpy(dtype=float)

    fraction = height / height[0]
    drops = -np.diff(fraction)
    k = int(np.nanargmax(drops))          # index of the last frame BEFORE the collapse
    total_loss = fraction[0] - fraction[-1]

    # Surface activity just before the collapse. The deposit-local change metric
    # is divided by the scene-wide one so that rig vibration and airborne dust,
    # which affect the whole frame, cancel.
    local = pd.to_numeric(run["temporal_local_binary_change_vs_prev"],
                          errors="coerce").to_numpy(dtype=float)
    scene = pd.to_numeric(run["temporal_binary_change_vs_prev"],
                          errors="coerce").to_numpy(dtype=float)
    quiet = (wind < BASELINE_WIND_MS) & np.isfinite(local)
    just_before = slice(max(0, k - 3), k + 1)
    if quiet.sum() >= 3:
        with np.errstate(invalid="ignore", divide="ignore"):
            normalised = local / scene
        precursor_gain = float(np.nanmedian(local[just_before]) / np.nanmedian(local[quiet]))
        precursor_gain_scene = float(np.nanmedian(normalised[just_before])
                                     / np.nanmedian(normalised[quiet]))
    else:
        precursor_gain = np.nan
        precursor_gain_scene = np.nan

    records.append({
        "experiment_id": experiment_id,
        "material": run["material_resolved"].iloc[0],
        "D": float(run["pipe_outer_diameter_used_mm"].iloc[0]),
        "mass_nominal_g": float(run["initial_mass_g_from_id"].iloc[0]),
        "repeat": float(run["repeat_no_from_id"].iloc[0]),
        "n_frames": int(len(run)),
        "H0_mm": float(height[0]),
        "A0_mm2": float(run["area_mm2"].iloc[0]),
        "FWHM0_mm": float(run["fwhm_mm"].iloc[0]),
        "frame_pre": int(run["frame"].iloc[k]),
        "t_pre_s": float(time[k]),
        "t_post_s": float(time[k + 1]),
        "U_pre": float(wind[k]),
        "U_post": float(wind[k + 1]),
        "velocity_uncertainty_ms": float(wind[k + 1] - wind[k]),
        "U_max": float(np.nanmax(wind)),
        "drop_fraction": float(drops[k]),
        "f_pre": float(fraction[k]),
        "residual_height_fraction": float(fraction[k + 1]),
        "final_height_fraction": float(fraction[-1]),
        "frac_in_biggest_step": float(drops[k] / total_loss) if total_loss > 1e-9 else np.nan,
        "n_events": int(np.nansum(drops > EVENT_DROP_FRACTION)),
        "multistage_failure": bool(np.nansum(drops > EVENT_DROP_FRACTION) >= 2),
        "frames_after_collapse": int(len(fraction) - 1 - (k + 1)),
        "dU_median": float(np.median(np.diff(wind))),
        "dU_max": float(np.max(np.diff(wind))),
        "raw_total_loss_fraction": float(total_loss),
        "smoothed_total_loss_fraction": float(1.0 - smoothed[-1] / smoothed[0]),
        "precursor_gain": precursor_gain,
        "precursor_gain_scene_normalised": precursor_gain_scene,
    })

events = pd.DataFrame(records).sort_values("experiment_id").reset_index(drop=True)
events["loss_missed_by_smoothing"] = (events["raw_total_loss_fraction"]
                                      - events["smoothed_total_loss_fraction"])
events["cell"] = (events["material"] + "_"
                  + events["D"].astype(int).astype(str) + "_"
                  + events["mass_nominal_g"].astype(int).astype(str))

# =============================================================================
# STEP 3.  Attach the master-table critical velocity for comparison
# =============================================================================

if os.path.exists(SUMMARY_CSV):
    summary = pd.read_csv(SUMMARY_CSV)
    summary = summary.loc[summary["experiment_id"].notna(),
                          ["experiment_id", "critical_wind_ms"]]
    summary = summary.rename(columns={"critical_wind_ms": "legacy_critical_wind_ms"})
    events = events.merge(summary, on="experiment_id", how="left")
else:
    print("WARNING: %s not found, legacy comparison skipped" % SUMMARY_CSV)
    events["legacy_critical_wind_ms"] = np.nan
events["legacy_minus_event_ms"] = events["legacy_critical_wind_ms"] - events["U_post"]

events.to_csv(os.path.join(OUTPUT_DIR, "collapse_event_dataset.csv"), index=False)
frames[[c for c in PERFRAME_COLUMNS if c in frames.columns]].to_csv(
    os.path.join(OUTPUT_DIR, "perframe_master.csv"), index=False)

print("Single-step failures (>80%% of height loss in one step): %d of %d"
      % (int((events["frac_in_biggest_step"] > 0.8).sum()), len(events)))
print("Median share in the largest step: %.1f%%  |  median distinct events: %.0f"
      % (100 * events["frac_in_biggest_step"].median(), events["n_events"].median()))
print("Velocity bracket (m/s): median %.3f, p90 %.3f, max %.3f"
      % (events["velocity_uncertainty_ms"].median(),
         events["velocity_uncertainty_ms"].quantile(0.9),
         events["velocity_uncertainty_ms"].max()))
print("Runs whose smoothed height misses >20%% of the observed loss: %d"
      % int((events["loss_missed_by_smoothing"] > 0.2).sum()))
print("Precursor gain before collapse: raw median %.2fx, scene-normalised median %.2fx"
      % (events["precursor_gain"].median(), events["precursor_gain_scene_normalised"].median()))

discrepant = events.loc[events["legacy_minus_event_ms"].abs() > 0.3]
discrepant.to_csv(os.path.join(OUTPUT_DIR, "runs_velocity_discrepancy.csv"), index=False)
print("Runs where the master table differs from the event by >0.3 m/s: %d" % len(discrepant))

# =============================================================================
# STEP 4.  Replicate scatter of each velocity definition over the condition cells
# =============================================================================
# Total spread, the spread between repeats of one condition, and the intraclass
# correlation, all as standard deviations of the log response so that the three
# are like-for-like.

scatter_rows = []
for label, column in [("event U_collapse", "U_post"),
                      ("legacy pipeline U_c", "legacy_critical_wind_ms")]:
    usable = events.loc[events[column] > 0, ["cell", column]].dropna()
    if len(usable) < 10:
        continue
    log_response = pd.DataFrame({"cell": usable["cell"].to_numpy(),
                                 "y": np.log(usable[column].to_numpy(dtype=float))})
    sizes = log_response.groupby("cell").size()
    repeated = sizes[sizes >= 2].index
    variances = log_response.groupby("cell")["y"].var(ddof=1).loc[repeated]
    sd_replicate = float(np.sqrt(np.average(variances, weights=sizes.loc[repeated] - 1)))
    sd_total = float(log_response["y"].std(ddof=1))
    scatter_rows.append({
        "response": label,
        "n": int(len(log_response)),
        "cells_with_repeats": int(len(repeated)),
        "sd_total_ln": sd_total,
        "sd_replicate_ln": sd_replicate,
        "icc": float(max(0.0, 1.0 - sd_replicate ** 2 / sd_total ** 2)),
    })

scatter = pd.DataFrame(scatter_rows)
scatter.to_csv(os.path.join(OUTPUT_DIR, "replicate_scatter.csv"), index=False)
print("\nReplicate scatter over the condition cells (all runs):")
print(scatter.to_string(index=False))

# =============================================================================
# STEP 5.  Grouped cross-validation of a log-linear Froude model
# =============================================================================
# Folds are drawn over the condition cells, so repeats of one condition never
# straddle a fold. Two velocity definitions x two analysis bases x three models.

events["shape_group"] = (events["A0_mm2"] / 1e6) / (events["H0_mm"] / 1000.0) ** 2
events["size_group"] = events["material"].map(D50_M) / (events["D"] / 1000.0)

PREVIOUSLY_EXCLUDED = ["exp_f_1_30_1", "exp_f_1_25_3"]

comparison_rows = []
for basis_label, basis in [("123 runs", events),
                           ("121 runs", events.loc[~events["experiment_id"].isin(PREVIOUSLY_EXCLUDED)])]:
    for response_label, response_column in [("event U_collapse", "U_post"),
                                            ("legacy pipeline U_c", "legacy_critical_wind_ms")]:
        if basis[response_column].isna().any() or (basis[response_column] <= 0).any():
            continue
        subset = basis.reset_index(drop=True)

        bulk = subset["material"].map(RHO_BULK).to_numpy(dtype=float)
        reduced_gravity = (bulk - RHO_A) / RHO_A * GRAVITY
        diameter_m = subset["D"].to_numpy(dtype=float) / 1000.0
        froude = subset[response_column].to_numpy(dtype=float) / np.sqrt(reduced_gravity * diameter_m)
        target = np.log(froude)

        for model_label, group_columns in [("material only", []),
                                           ("+A0/H0^2", ["shape_group"]),
                                           ("+A0/H0^2 +d50/D", ["shape_group", "size_group"])]:
            design = pd.get_dummies(subset["material"], prefix="material").astype(float)
            for name in group_columns:
                design[name] = np.log(subset[name].to_numpy(dtype=float))
            matrix = design.to_numpy(dtype=float)

            cells = subset["cell"].unique().copy()
            np.random.default_rng(CV_SEED).shuffle(cells)
            prediction = np.full(len(subset), np.nan)
            for fold in np.array_split(cells, N_CV_FOLDS):
                in_test = subset["cell"].isin(fold).to_numpy()
                coefficients, _, _, _ = np.linalg.lstsq(matrix[~in_test], target[~in_test], rcond=None)
                prediction[in_test] = matrix[in_test] @ coefficients

            residual = target - prediction
            comparison_rows.append({
                "basis": basis_label,
                "response": response_label,
                "model": model_label,
                "cv_r2": round(float(1.0 - np.sum(residual ** 2)
                                     / np.sum((target - target.mean()) ** 2)), 3),
                "cv_rmse_ln_fr": round(float(np.sqrt(np.mean(residual ** 2))), 4),
            })

comparison = pd.DataFrame(comparison_rows)
comparison.to_csv(os.path.join(OUTPUT_DIR, "velocity_definition_comparison.csv"), index=False)
print("\nGrouped cross-validation of ln Fr:")
print(comparison.to_string(index=False))

# =============================================================================
# STEP 6.  Residual deposit left on the pipe after the collapse
# =============================================================================

residual_table = (events.groupby(["material", "D"])["residual_height_fraction"]
                  .agg(["count", "median"]).round(3))
residual_table.to_csv(os.path.join(OUTPUT_DIR, "residual_deposit_fraction.csv"))
print("\nResidual deposit fraction after collapse:")
print(residual_table.to_string())

# =============================================================================
# STEP 7.  Diagnostic figure
# =============================================================================

plt.rcParams.update({"font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8,
                     "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7,
                     "xtick.direction": "out", "ytick.direction": "out", "savefig.dpi": 300})
figure, axes = plt.subplots(1, 3, figsize=(11.5, 3.5))

# (a) every height trace against wind speed
for _, run in frames.groupby("experiment_id"):
    run = run.sort_values("frame")
    height = run["raw_max_height_mm"].to_numpy(dtype=float)
    axes[0].plot(run["wind_ms"], height / height[0], lw=0.5, alpha=0.35,
                 color=MATERIAL_COLOUR[run["material_resolved"].iloc[0]])
for material in MATERIAL_COLOUR:
    axes[0].plot([], [], color=MATERIAL_COLOUR[material], lw=1.4, label=MATERIAL_LABEL[material])
axes[0].set_xlabel("wind speed $U$ (m s$^{-1}$)")
axes[0].set_ylabel("deposit height $H/H_0$")
axes[0].legend(frameon=False, loc="lower left")
axes[0].margins(0.04)

# (b) how much of the loss is in the single largest step
share = events["frac_in_biggest_step"].clip(upper=1.0).dropna() * 100.0
axes[1].hist(share, bins=np.arange(40, 102.5, 2.5), color="0.55", edgecolor="white", lw=0.4)
axes[1].axvline(80, color="#d62728", lw=1.2, ls="--")
axes[1].text(78, axes[1].get_ylim()[1] * 0.92,
             "%d of %d runs" % (int((share > 80).sum()), len(events)),
             ha="right", color="#d62728")
axes[1].set_xlabel("share of total height loss in the single largest step (%)")
axes[1].set_ylabel("number of runs")

# (c) master-table velocity against the collapse event
for material, by_material in events.groupby("material"):
    for diameter, subset in by_material.groupby("D"):
        axes[2].scatter(subset["U_post"], subset["legacy_critical_wind_ms"], s=26,
                        facecolors=MATERIAL_COLOUR[material] if diameter == 31 else "none",
                        edgecolors=MATERIAL_COLOUR[material],
                        marker="s" if diameter == 31 else "o", lw=0.9)
upper = float(np.nanmax([events["U_post"].max(), events["legacy_critical_wind_ms"].max()])) * 1.06
axes[2].plot([0, upper], [0, upper], color="0.4", lw=0.8, zorder=0)
axes[2].set_xlim(0, upper)
axes[2].set_ylim(0, upper)
worst = events.loc[events["legacy_minus_event_ms"].idxmin()]
axes[2].annotate("%s\nreported %.2f m s$^{-1}$,\ncollapse at %.2f"
                 % (worst["experiment_id"], worst["legacy_critical_wind_ms"], worst["U_post"]),
                 (worst["U_post"], worst["legacy_critical_wind_ms"]),
                 xytext=(0.33 * upper, 0.05 * upper), fontsize=6, color="#d62728",
                 arrowprops=dict(arrowstyle="-", lw=0.7, color="#d62728"))
axes[2].plot([], [], "o", mfc="none", mec="0.3", label="21 mm pipe")
axes[2].plot([], [], "s", color="0.3", label="31 mm pipe")
axes[2].set_xlabel("collapse-event velocity $U_{coll}$ (m s$^{-1}$)")
axes[2].set_ylabel("master-table critical velocity (m s$^{-1}$)")
axes[2].legend(frameon=False, loc="lower right")

for axis in axes:
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
figure.tight_layout()
for letter, axis in zip("abc", axes):
    box = axis.get_position()
    figure.text(box.x0 - 0.035, box.y1 + 0.045, letter,
                fontweight="bold", fontsize=11, va="bottom", ha="left")
figure.savefig(os.path.join(OUTPUT_DIR, "fig_collapse_event.png"))

print("\nWrote tables and fig_collapse_event.png to %s" % OUTPUT_DIR)
