#!/usr/bin/env python3
r"""Detect the deposit collapse event in each run and build the event-level dataset.

Why this script exists
----------------------
`process_dust_pile_from_geometry.py` writes two height series per frame:

* ``raw_max_height_mm``  -- the outline height measured in that frame;
* ``max_height_mm``      -- the same series after a rolling median of width 5
  (``HEIGHT_SMOOTH_ROLLING_MEDIAN_WINDOW``) followed by isotonic
  non-increasing regression and ``np.minimum.accumulate``
  (``HEIGHT_SMOOTH_ENFORCE_NONINCREASING``).

`build_experiment_master.py` selects its critical frame from the smoothed
series, as the frame of largest cumulative height loss, breaking ties towards
the lowest wind speed. Both choices are unsafe for these experiments, because
the deposit does not erode progressively: in 111 of the 123 runs more than
80 per cent of the total height loss occurs in a single frame-to-frame step
(median share 100 per cent, median one drop event above 2 per cent of the
initial height). When that single step falls in the last frames of a run, a
width-5 rolling median erases it, the smoothed series then records only an
early measurement fluctuation, and the tie-break returns the earliest
low-wind frame carrying that fluctuation.

The consequence is not hypothetical. In 13 of 123 runs the smoothed series
misses more than 20 per cent of the height loss actually observed. The extreme
case is ``exp_f_1_30_1``: its smoothed height falls once, by 0.139 mm at
U = 0.207 m/s, and never again, so the master table reports a critical velocity
of 0.207 m/s; the raw series shows the deposit holding at 99 per cent of its
initial height until U = 5.40 m/s and collapsing to 12.6 per cent at
U = 6.98 m/s. That run had previously been excluded from analysis as an
outlier. It is an ordinary run.

What this script computes
-------------------------
For every run it locates the collapse as the largest single frame-to-frame
decrease of ``raw_max_height_mm`` and reports

* ``U_pre`` / ``U_post`` -- wind speed at the last pre-collapse frame and at the
  collapse frame. ``U_post`` is the event-based critical velocity;
* ``velocity_uncertainty_ms`` -- the bracket ``U_post - U_pre``, i.e. the
  velocity resolution with which that run's threshold was measured;
* ``residual_height_fraction`` -- the height fraction surviving the collapse;
* abruptness and multi-stage flags, so runs where a single-event definition is
  least safe can be reviewed;
* the inter-frame image-change precursor metrics, raw and normalised by the
  scene-wide change metric.

It then reports two validations:

* replicate scatter and ICC of the log response over the 42 condition cells,
  for the event velocity and for the legacy pipeline velocity;
* grouped cross-validated RMSE of a log-linear model in the Froude number
  built on each velocity definition.

Provenance of the constants
---------------------------
* ``RHO_A = 1.20`` kg/m3 and ``GRAVITY = 9.80665`` m/s2 match
  ``compute_pile_forces_angle_based.py``.
* ``D50`` are measured by laser diffraction at CERTH and reported in the
  Ioannidou MEng thesis: wheat flour 57.04, biochar 35.83, CaO 12.92 um.
* ``RHO_BULK`` are literature-selected bulk densities, positioned inside
  compiled literature ranges by the measured d50. They are NOT the densities
  hard-coded in ``compute_pile_forces_angle_based.py``, which are particle
  densities (1470 / 1550 / 3340 kg/m3) and over-estimate the bulk density by
  roughly a factor of three, differently for each powder.

Usage
-----
    python wind-tunnel/scripts/extract_collapse_events.py
    python wind-tunnel/scripts/extract_collapse_events.py --root "E:\...\Processed" --out results

The default root is ``processed/summary_results_extracted`` at the repository
root, which is what ``extract_summary_results.py`` produces. Outputs are
written to ``--out`` (default ``processed/collapse_events``). Requires numpy,
pandas and matplotlib.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

# =============================================================================
# Configuration
# =============================================================================

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROOT = REPO_ROOT / "processed" / "summary_results_extracted"
DEFAULT_OUT = REPO_ROOT / "processed" / "collapse_events"
METHOD_DIR_EXACT = "method_canny_outermost_column_INTENSITYRISE_STRICT_TEMPORAL_LOCK_NO_REFRESH"

RHO_A = 1.20          # kg/m3, as in compute_pile_forces_angle_based.py
GRAVITY = 9.80665     # m/s2, as in compute_pile_forces_angle_based.py

D50_M = {"biochar": 35.83e-6, "cao": 12.92e-6, "flour": 57.04e-6}
RHO_BULK = {"biochar": 300.0, "cao": 600.0, "flour": 510.0}

MATERIAL_LABEL = {"biochar": "biochar", "flour": "wheat flour", "cao": "CaO"}
MATERIAL_COLOUR = {"biochar": "#1f77b4", "flour": "#ff7f0e", "cao": "#7B3FA0"}

# Frames below this wind speed define the quiescent baseline of the
# inter-frame change metrics used for the precursor test.
BASELINE_WIND_MS = 1.0

# A drop of this fraction of the initial height counts as a distinct event.
EVENT_DROP_FRACTION = 0.02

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


# =============================================================================
# Loading
# =============================================================================

def find_summary_files(root: Path) -> list[Path]:
    """Locate one force-processed per-frame summary per experiment."""
    files = sorted(root.glob(f"*/{METHOD_DIR_EXACT}/summary_results_exp_*.csv"))
    if not files:
        files = sorted(root.glob("**/summary_results_exp_*.csv"))
    return files


def load_per_frame(root: Path) -> pd.DataFrame:
    files = find_summary_files(root)
    if not files:
        raise SystemExit(f"No summary_results_exp_*.csv found under {root}")
    frames = []
    for path in files:
        frame = pd.read_csv(path)
        frame["source_file"] = str(path)
        frames.append(frame)
    merged = pd.concat(frames, ignore_index=True)
    return merged.sort_values(["experiment_id", "frame"]).reset_index(drop=True)


# =============================================================================
# Event detection
# =============================================================================

def collapse_event(run: pd.DataFrame) -> dict:
    """Describe the single largest height-loss step of one run.

    The collapse is taken on the UNSMOOTHED height, so that a step occurring in
    the final frames is not removed by the rolling median applied upstream.
    """
    run = run.sort_values("frame").reset_index(drop=True)
    wind = run["wind_ms"].to_numpy(dtype=float)
    time = run["time_sec"].to_numpy(dtype=float)
    height = run["raw_max_height_mm"].to_numpy(dtype=float)
    fraction = height / height[0]
    drops = -np.diff(fraction)

    index = int(np.nanargmax(drops))            # last frame before the collapse
    total_loss = fraction[0] - fraction[-1]
    smoothed = pd.to_numeric(run["max_height_mm"], errors="coerce").to_numpy(dtype=float)

    record = {
        "experiment_id": run["experiment_id"].iloc[0],
        "material": run["material_resolved"].iloc[0],
        "D": float(run["pipe_outer_diameter_used_mm"].iloc[0]),
        "mass_nominal_g": float(run["initial_mass_g_from_id"].iloc[0]),
        "repeat": float(run["repeat_no_from_id"].iloc[0]),
        "n_frames": int(len(run)),
        "H0_mm": float(height[0]),
        "A0_mm2": float(run["area_mm2"].iloc[0]),
        "FWHM0_mm": float(run["fwhm_mm"].iloc[0]),
        "frame_pre": int(run["frame"].iloc[index]),
        "t_pre_s": float(time[index]),
        "t_post_s": float(time[index + 1]),
        "U_pre": float(wind[index]),
        "U_post": float(wind[index + 1]),
        "velocity_uncertainty_ms": float(wind[index + 1] - wind[index]),
        "U_max": float(np.nanmax(wind)),
        "drop_fraction": float(drops[index]),
        "f_pre": float(fraction[index]),
        "residual_height_fraction": float(fraction[index + 1]),
        "final_height_fraction": float(fraction[-1]),
        "frac_in_biggest_step": float(drops[index] / total_loss) if total_loss > 1e-9 else np.nan,
        "n_events": int((drops > EVENT_DROP_FRACTION).sum()),
        "frames_after_collapse": int(len(fraction) - 1 - (index + 1)),
        "dU_median": float(np.median(np.diff(wind))),
        "dU_max": float(np.max(np.diff(wind))),
        "raw_total_loss_fraction": float(total_loss),
        "smoothed_total_loss_fraction": float(1.0 - smoothed[-1] / smoothed[0]),
    }
    record["multistage_failure"] = record["n_events"] >= 2
    record["loss_missed_by_smoothing"] = (
        record["raw_total_loss_fraction"] - record["smoothed_total_loss_fraction"]
    )
    record.update(precursor_metrics(run, index))
    return record


def precursor_metrics(run: pd.DataFrame, index: int) -> dict:
    """Surface-activity gain before the collapse, raw and scene-normalised.

    ``temporal_local_binary_change_vs_prev`` is restricted to the deposit
    neighbourhood, ``temporal_binary_change_vs_prev`` covers the whole frame.
    Dividing one by the other cancels scene-wide change (rig vibration,
    airborne dust), leaving only activity localised on the deposit.
    """
    wind = run["wind_ms"].to_numpy(dtype=float)
    local = pd.to_numeric(run["temporal_local_binary_change_vs_prev"], errors="coerce").to_numpy(float)
    scene = pd.to_numeric(run["temporal_binary_change_vs_prev"], errors="coerce").to_numpy(float)

    baseline = (wind < BASELINE_WIND_MS) & np.isfinite(local)
    window = slice(max(0, index - 3), index + 1)
    if baseline.sum() < 3:
        return {"precursor_gain": np.nan, "precursor_gain_scene_normalised": np.nan}

    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = local / scene
    return {
        "precursor_gain": float(np.nanmedian(local[window]) / np.nanmedian(local[baseline])),
        "precursor_gain_scene_normalised": float(
            np.nanmedian(ratio[window]) / np.nanmedian(ratio[baseline])
        ),
    }


def build_event_table(per_frame: pd.DataFrame) -> pd.DataFrame:
    records = [collapse_event(run) for _, run in per_frame.groupby("experiment_id")]
    events = pd.DataFrame(records)
    events["cell"] = (
        events["material"] + "_" + events["D"].astype(int).astype(str)
        + "_" + events["mass_nominal_g"].astype(int).astype(str)
    )
    return events.sort_values("experiment_id").reset_index(drop=True)


def attach_legacy_velocity(events: pd.DataFrame, summary_csv: Path) -> pd.DataFrame:
    """Join the master-table critical velocity so the two can be compared."""
    if not summary_csv.exists():
        events["legacy_critical_wind_ms"] = np.nan
        events["legacy_minus_event_ms"] = np.nan
        return events
    summary = pd.read_csv(summary_csv)
    summary = summary.loc[summary["experiment_id"].notna(), ["experiment_id", "critical_wind_ms"]]
    summary = summary.rename(columns={"critical_wind_ms": "legacy_critical_wind_ms"})
    events = events.merge(summary, on="experiment_id", how="left")
    events["legacy_minus_event_ms"] = events["legacy_critical_wind_ms"] - events["U_post"]
    return events


# =============================================================================
# Validation
# =============================================================================

def replicate_scatter(events: pd.DataFrame, column: str) -> dict:
    """Total spread, replicate spread and ICC of a log response over the cells."""
    data = events.loc[events[column] > 0, ["cell", column]].dropna()
    values = np.log(data[column].to_numpy(dtype=float))
    frame = pd.DataFrame({"cell": data["cell"].to_numpy(), "y": values})
    sizes = frame.groupby("cell").size()
    repeated = sizes[sizes >= 2].index
    variances = frame.groupby("cell")["y"].var(ddof=1).loc[repeated]
    within = float(np.sqrt(np.average(variances, weights=sizes.loc[repeated] - 1)))
    total = float(frame["y"].std(ddof=1))
    return {
        "n": int(len(frame)),
        "cells_with_repeats": int(len(repeated)),
        "sd_total_ln": total,
        "sd_replicate_ln": within,
        "icc": float(max(0.0, 1.0 - within**2 / total**2)),
    }


def froude(events: pd.DataFrame, velocity_column: str) -> np.ndarray:
    rho_b = events["material"].map(RHO_BULK).to_numpy(dtype=float)
    reduced_gravity = (rho_b - RHO_A) / RHO_A * GRAVITY
    diameter = events["D"].to_numpy(dtype=float) / 1000.0
    return events[velocity_column].to_numpy(dtype=float) / np.sqrt(reduced_gravity * diameter)


def grouped_cv(events: pd.DataFrame, response: np.ndarray, groups: list[str],
               n_folds: int = 6, seed: int = 0) -> tuple[float, float]:
    """Cross-validated RMSE and R2 of a log-linear model, folds over condition cells."""
    design = pd.get_dummies(events["material"], prefix="material").astype(float)
    for name in groups:
        design[name] = np.log(events[name].to_numpy(dtype=float))
    matrix = design.to_numpy(dtype=float)
    target = np.log(response)

    cells = events["cell"].unique().copy()
    np.random.default_rng(seed).shuffle(cells)
    prediction = np.full(len(events), np.nan)
    for fold in np.array_split(cells, n_folds):
        test = events["cell"].isin(fold).to_numpy()
        coefficients, *_ = np.linalg.lstsq(matrix[~test], target[~test], rcond=None)
        prediction[test] = matrix[test] @ coefficients

    residual = target - prediction
    rmse = float(np.sqrt(np.mean(residual**2)))
    r2 = float(1.0 - np.sum(residual**2) / np.sum((target - target.mean())**2))
    return r2, rmse


def velocity_definition_comparison(events: pd.DataFrame) -> pd.DataFrame:
    """Score both velocity definitions on the full and on the historical subset."""
    events = events.copy()
    events["shape"] = (events["A0_mm2"] / 1e6) / (events["H0_mm"] / 1000.0) ** 2
    events["size_ratio"] = events["material"].map(D50_M) / (events["D"] / 1000.0)

    previously_excluded = {"exp_f_1_30_1", "exp_f_1_25_3"}
    bases = [
        ("123 runs", events),
        ("121 runs", events.loc[~events["experiment_id"].isin(previously_excluded)]),
    ]
    responses = [("event U_collapse", "U_post"), ("legacy pipeline U_c", "legacy_critical_wind_ms")]
    models = [("material only", []), ("+A0/H0^2", ["shape"]),
              ("+A0/H0^2 +d50/D", ["shape", "size_ratio"])]

    rows = []
    for basis, subset in bases:
        for label, column in responses:
            if subset[column].isna().any() or (subset[column] <= 0).any():
                continue
            response = froude(subset, column)
            for model_label, groups in models:
                r2, rmse = grouped_cv(subset.reset_index(drop=True), response, groups)
                rows.append({"basis": basis, "response": label, "model": model_label,
                             "cv_r2": round(r2, 3), "cv_rmse_ln_fr": round(rmse, 4)})
    return pd.DataFrame(rows)


# =============================================================================
# Figure
# =============================================================================

def make_figure(per_frame: pd.DataFrame, events: pd.DataFrame, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8,
                         "xtick.labelsize": 7, "ytick.labelsize": 7,
                         "legend.fontsize": 7, "xtick.direction": "out",
                         "ytick.direction": "out", "savefig.dpi": 300})
    figure, axes = plt.subplots(1, 3, figsize=(11.5, 3.5))

    axis = axes[0]
    for _, run in per_frame.groupby("experiment_id"):
        run = run.sort_values("frame")
        height = run["raw_max_height_mm"].to_numpy(dtype=float)
        axis.plot(run["wind_ms"], height / height[0], lw=0.5, alpha=0.35,
                  color=MATERIAL_COLOUR[run["material_resolved"].iloc[0]])
    for material, colour in MATERIAL_COLOUR.items():
        axis.plot([], [], color=colour, lw=1.4, label=MATERIAL_LABEL[material])
    axis.set_xlabel("wind speed $U$ (m s$^{-1}$)")
    axis.set_ylabel("deposit height $H/H_0$")
    axis.legend(frameon=False, loc="lower left")
    axis.margins(0.04)

    axis = axes[1]
    share = (events["frac_in_biggest_step"].clip(upper=1.0).dropna() * 100.0)
    axis.hist(share, bins=np.arange(40, 102.5, 2.5), color="0.55", edgecolor="white", lw=0.4)
    axis.axvline(80, color="#d62728", lw=1.2, ls="--")
    axis.text(78, axis.get_ylim()[1] * 0.92, f"{int((share > 80).sum())} of {len(events)} runs",
              ha="right", color="#d62728")
    axis.set_xlabel("share of total height loss in the single largest step (%)")
    axis.set_ylabel("number of runs")

    axis = axes[2]
    for material, by_material in events.groupby("material"):
        for diameter, subset in by_material.groupby("D"):
            axis.scatter(subset["U_post"], subset["legacy_critical_wind_ms"], s=26,
                         facecolors=MATERIAL_COLOUR[material] if diameter == 31 else "none",
                         edgecolors=MATERIAL_COLOUR[material],
                         marker="s" if diameter == 31 else "o", lw=0.9)
    upper = float(np.nanmax([events["U_post"].max(), events["legacy_critical_wind_ms"].max()])) * 1.06
    axis.plot([0, upper], [0, upper], color="0.4", lw=0.8, zorder=0)
    axis.set_xlim(0, upper)
    axis.set_ylim(0, upper)
    worst = events.loc[events["legacy_minus_event_ms"].idxmin()]
    axis.annotate(f"{worst['experiment_id']}\nreported {worst['legacy_critical_wind_ms']:.2f}"
                  f" m s$^{{-1}}$,\ncollapse at {worst['U_post']:.2f}",
                  (worst["U_post"], worst["legacy_critical_wind_ms"]),
                  xytext=(0.33 * upper, 0.05 * upper), fontsize=6, color="#d62728",
                  arrowprops=dict(arrowstyle="-", lw=0.7, color="#d62728"))
    axis.plot([], [], "o", mfc="none", mec="0.3", label="21 mm pipe")
    axis.plot([], [], "s", color="0.3", label="31 mm pipe")
    axis.set_xlabel("collapse-event velocity $U_{coll}$ (m s$^{-1}$)")
    axis.set_ylabel("master-table critical velocity (m s$^{-1}$)")
    axis.legend(frameon=False, loc="lower right")

    for axis in axes:
        axis.spines["top"].set_visible(False)
        axis.spines["right"].set_visible(False)
    figure.tight_layout()
    for letter, axis in zip("abc", axes):
        box = axis.get_position()
        figure.text(box.x0 - 0.035, box.y1 + 0.045, letter, fontweight="bold",
                    fontsize=11, va="bottom", ha="left")
    figure.savefig(path)


# =============================================================================
# Entry point
# =============================================================================

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT,
                        help="folder holding results_exp_*/<method>/summary_results_exp_*.csv")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT,
                        help="output folder for tables and the figure")
    parser.add_argument("--summary-csv", type=Path,
                        default=REPO_ROOT / "excels" / "results_summary_ALL_kk.csv",
                        help="master table used only to compare the legacy critical velocity")
    parser.add_argument("--no-figure", action="store_true")
    arguments = parser.parse_args()
    arguments.out.mkdir(parents=True, exist_ok=True)

    per_frame = load_per_frame(arguments.root)
    print(f"Loaded {len(per_frame)} frames from "
          f"{per_frame['experiment_id'].nunique()} experiments under {arguments.root}")

    events = attach_legacy_velocity(build_event_table(per_frame), arguments.summary_csv)
    events.to_csv(arguments.out / "collapse_event_dataset.csv", index=False)
    per_frame[[c for c in PERFRAME_COLUMNS if c in per_frame.columns]].to_csv(
        arguments.out / "perframe_master.csv", index=False)

    abrupt = int((events["frac_in_biggest_step"] > 0.8).sum())
    print(f"Single-step failures (>80% of height loss in one step): {abrupt} of {len(events)}")
    print(f"Median share in the largest step: "
          f"{100 * events['frac_in_biggest_step'].median():.1f}%  |  "
          f"median distinct events: {events['n_events'].median():.0f}")
    print(f"Velocity bracket (m/s): median {events['velocity_uncertainty_ms'].median():.3f}, "
          f"p90 {events['velocity_uncertainty_ms'].quantile(0.9):.3f}, "
          f"max {events['velocity_uncertainty_ms'].max():.3f}")
    print(f"Runs whose smoothed height misses >20% of the observed loss: "
          f"{int((events['loss_missed_by_smoothing'] > 0.2).sum())}")
    print("Precursor gain before collapse: raw median "
          f"{events['precursor_gain'].median():.2f}x, "
          f"scene-normalised median {events['precursor_gain_scene_normalised'].median():.2f}x")

    discrepant = events.loc[events["legacy_minus_event_ms"].abs() > 0.3]
    discrepant.to_csv(arguments.out / "runs_velocity_discrepancy.csv", index=False)
    print(f"Runs where the master table differs from the event by >0.3 m/s: {len(discrepant)}")

    scatter_rows = []
    for label, column in [("event U_collapse", "U_post"),
                          ("legacy pipeline U_c", "legacy_critical_wind_ms")]:
        if events[column].notna().all():
            scatter_rows.append({"response": label, **replicate_scatter(events, column)})
    scatter = pd.DataFrame(scatter_rows)
    scatter.to_csv(arguments.out / "replicate_scatter.csv", index=False)
    print("\nReplicate scatter over the condition cells (all runs):")
    print(scatter.to_string(index=False))

    comparison = velocity_definition_comparison(events)
    comparison.to_csv(arguments.out / "velocity_definition_comparison.csv", index=False)
    print("\nGrouped cross-validation of ln Fr:")
    print(comparison.to_string(index=False))

    residual = events.loc[events["residual_height_fraction"] > 0].copy()
    residual["ln_residual"] = np.log(residual["residual_height_fraction"])
    by_condition = (residual.groupby(["material", "D"])["residual_height_fraction"]
                    .agg(["count", "median"]).round(3))
    by_condition.to_csv(arguments.out / "residual_deposit_fraction.csv")
    print("\nResidual deposit fraction after collapse:")
    print(by_condition.to_string())

    if not arguments.no_figure:
        make_figure(per_frame, events, arguments.out / "fig_collapse_event.png")
        print(f"\nFigure written to {arguments.out / 'fig_collapse_event.png'}")
    print(f"Tables written to {arguments.out}")


if __name__ == "__main__":
    main()
