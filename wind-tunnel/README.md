# Wind-Tunnel Dust Pile Analysis

> **Where the scripts live.** Everything below is under `wind-tunnel/scripts/` of the
> repository, that is `<repo>/wind-tunnel/wind-tunnel/scripts/` on disk, because the
> Python package sits in a folder of the same name as the repository. Run the commands
> in this file from the repository root. The analysis scripts resolve their own default
> paths from their location, so they work from any working directory.

Python scripts used for camera acquisition, image-based pile-outline processing, force estimation, and experiment-level analysis of powder-pile resuspension experiments on cylindrical pipe surfaces.

The workflow was developed for thesis experiments where a powder pile is deposited on the crown of a pipe inside a wind tunnel and monitored with a TIS camera during a controlled wind-speed ramp.

## Repository Structure

```text
scripts/
  tis_camera_recorder.py                 # records TIFF image sequences from one or two TIS cameras
  tisgrabber.py                          # Python wrapper around the TIS vendor DLL
  geometry_setup.py                      # interactive calibration and pipe/contact-point setup
  process_dust_pile_from_geometry.py     # batch pile-outline extraction and image-analysis metrics
  compute_pile_forces_angle_based.py     # geometry, mass, drag and friction post-processing
  build_experiment_master.py             # experiment-level master table for plotting and analysis
  extract_collapse_events.py             # collapse-event detection, event dataset and validation
  hill_climb_collapse.py                 # dimensionless correlation of the collapse condition
  fit_froude_correlation.py              # manuscript Equation 4 and Figure 5
docs/
  analysis_pipeline.md
vendor/
  .gitkeep                               # place local TIS DLL files here if needed; do not commit them
requirements.txt
install_requirements.bat
```

## Workflow

1. Record image sequences with `scripts/tis_camera_recorder.py`.
2. Create geometry files with `scripts/geometry_setup.py`.
3. Run pile-outline image analysis with `scripts/process_dust_pile_from_geometry.py`.
4. Estimate pile geometry and force terms with `scripts/compute_pile_forces_angle_based.py`.
5. Build the experiment-level master table with `scripts/build_experiment_master.py`.
6. Detect the collapse events and validate the critical velocity with `scripts/extract_collapse_events.py`.
7. Fit the dimensionless correlation with `scripts/hill_climb_collapse.py`.
8. Rebuild the manuscript correlation and Figure 5 with `scripts/fit_froude_correlation.py`.
9. Use the master CSV and the event dataset for thesis plots, comparisons, and nondimensional analysis.

## Main Outputs

The image-analysis step creates frame-by-frame summaries such as:

```text
summary_canny_outermost_column.csv
```

The force post-processing step creates:

```text
summary_results_<experiment_id>.csv
```

The master-table step creates:

```text
00_fast_experiment_master.csv
00_fast_per_frame_light.csv
00_fast_run_summary.txt
```

The collapse-event step creates, under `processed/collapse_events/`:

```text
collapse_event_dataset.csv
perframe_master.csv
runs_velocity_discrepancy.csv
replicate_scatter.csv
velocity_definition_comparison.csv
residual_deposit_fraction.csv
fig_collapse_event.png
```

The correlation step creates, under `processed/hill_climb/`:

```text
dimensionless_dataset_event.csv
group_provenance.csv
hill_climb_results.csv
bootstrap_coefficients.csv
bootstrap_coefficient_summary.csv
oracle_benchmark.csv
fig_hillclimb_parity.png
```

## Expected Processed Folder Structure

```text
Processed/
  results_exp_b_1_5_1/
    geometry/
    method_canny_outermost_column_INTENSITYRISE_STRICT_TEMPORAL_LOCK_NO_REFRESH/
      summary_canny_outermost_column.csv
      summary_results_exp_b_1_5_1.csv
```

## Configuration

### Extract selected summaries from a project 7z archive

From the repository root, run:

```powershell
python wind-tunnel/scripts/extract_summary_results.py "E:\data\Processed.7z"
```

The script reads `source_summary_results_path_relative` from the second sheet
of `excels/results_summary_ALL_kk.xlsx` and extracts only those files into
`summary_results_extracted/`, preserving their relative folders. If a relative
path is blank, it recovers the suffix starting at `results_exp_` from
`source_summary_results_path`. All experiment rows are included, including
filtered or hidden rows. The workbook is not modified.

Use `--dry-run` to check matches without writing files, `--output "E:\selected"`
to choose a destination, or `--workbook "E:\data\results.xlsx"` to choose another
workbook. Containing archive folders such as `Camera/Processed/` are handled
automatically. Matching ignores case and accepts either slash style, but requires
the complete relative path; ambiguous matches are reported rather than guessed.

Existing files are left unchanged unless `--overwrite` is supplied. An
`extraction_report.csv` records each experiment's path, fallback use, matching
archive member, and extraction status. Missing, ambiguous, invalid, or failed
files produce exit code 1. Requires `openpyxl` (already in `requirements.txt`)
and the 7-Zip CLI (`7z` on `PATH` or in `C:\Program Files\7-Zip`; use `--7z-bin`
to point elsewhere). Without 7-Zip, `pip install py7zr` is used as a fallback.
The archive must be `.7z`, not ZIP. All selected files are extracted in a single
pass, which matters for large solid archives.

The scripts keep the original Windows paths as defaults. Update the paths at the top of each script, or use environment variables where supported.

Common paths:

| Variable / setting | Meaning |
|---|---|
| `EXPERIMENT_EXCEL` | Excel file listing experiment folders and metadata |
| `BASE_OUT_DIR` | Root folder where `results_<experiment>` folders are written/read |
| `HZ_CAL_PATH` | Optional Hz-to-m/s calibration table |
| `TIS_CAMERA_DIR` | Folder containing `tisgrabber.py` and the TIS DLL |
| `CAMERA_OUTPUT_DIR` | Folder where recorded TIFF sequences are saved |

Example PowerShell usage:

```powershell
$env:EXPERIMENT_EXCEL = "E:\Ioannidou_Camera_recordings\Camera\excels\allexpm.xlsx"
$env:BASE_OUT_DIR = "E:\Ioannidou_Camera_recordings\Camera\Processed"
python scripts/process_dust_pile_from_geometry.py
```

For the post-processing scripts, update:

```python
BASE_OUT_DIR = Path(r"E:\Ioannidou_Camera_recordings\Camera\Processed")
```

so it points to the folder containing the processed experiment results.

## Excel Input Columns

The geometry and analysis scripts expect an Excel sheet with at least:

- `folder_path`: folder containing the TIFF sequence for one experiment
- `checkerboard_image`: checkerboard calibration image used by the geometry script

Useful optional columns are carried into the outputs when present:

- `experiment_id`
- `material`
- `initial_mass_g`
- `ramp_duration_s`
- `max_frequency_hz`
- `pipe_diameter_mm`
- `exclude_frames`

## Script Explanations

### `tis_camera_recorder.py`

Records the raw image sequences. It detects one or two TIS cameras, asks for frame rate, exposure, duration and the phase-switch point, then saves frames as lossless TIFF images. It also writes `frame_timestamps.csv`, which helps the analysis map frames to elapsed time.

### `tisgrabber.py`

Provides the low-level `ctypes` interface to the TIS `tisgrabber_x64.dll` library. The recorder uses it to open the camera, read image buffers and set callback functions.

### `geometry_setup.py`

Creates the fixed geometry reference used by the analysis. For each experiment, it asks the user to click checkerboard corners for perspective calibration, three points on the pipe to fit the pipe circle, and left/right pile-base contact points on the first and last frames. The output is saved as JSON files under `results_<experiment>/geometry/`.

### `process_dust_pile_from_geometry.py`

Runs the full batch image analysis using the saved geometry. It crops around the pipe, masks the pipe region, extracts the powder-pile outline, calculates pile height, area, centroid position, asymmetry and angle-of-repose metrics, and converts frame time to wind frequency/speed when calibration data are available.

### `compute_pile_forces_angle_based.py`

Reads each processed frame summary and estimates pile volume, mass remaining on the pipe, projected frontal area, curved pipe contact area, drag force, maximum static friction force, and drag-to-friction ratio.

The pile is approximated as an elliptical cone:

```text
B = H / tan(theta_measured)
A = H / tan(theta_material)
```

where `B` is the semi-axis across the pipe, `A` is the semi-axis along the pipe, `H` is pile height, `theta_measured` comes from the image-analysis summary, and `theta_material` is a material angle of repose set in the script.

No fixed axis ratio is forced. The calculated `A/B` value is reported in the output.

### `build_experiment_master.py`

Reads the force-processed summaries and reduces each experiment to one row. It keeps initial, final, maximum, minimum, and critical values for the main measured and calculated quantities.

The critical point is the collapse event: the frame of the largest single frame-to-frame decrease of the unsmoothed height `raw_max_height_mm`. The previous definition, the largest cumulative height loss of the smoothed height with ties broken towards the lower wind speed, is kept alongside it under the `legacy_critical_*` prefix.

The change matters because the deposit fails in one step rather than eroding progressively, and the upstream rolling median removes a step that falls in the last frames of a run. `docs/analysis_pipeline.md` gives the evidence and the affected runs. Four descriptive columns are added: `critical_velocity_bracket_ms`, `residual_height_fraction`, `collapse_share_of_total_loss` and `collapse_event_count`.

The real loading used in the master table is the estimated pile mass remaining on the pipe, not the nominal mass originally added with the funnel.

`BASE_OUT_DIR` and `MASTER_OUT_DIR` can be set as environment variables instead of editing the script, so the same code runs against the acquisition drive and against the extracted copy committed under `processed/summary_results_extracted`.

### `extract_collapse_events.py`

Detects the collapse event in every run and writes the event-level dataset, independently of the master table. For each run it reports the velocity bracket around the collapse, the residual deposit fraction, abruptness and multi-stage flags, and the inter-frame image-change precursor metrics normalised by the scene-wide change metric.

It then validates the definition: replicate scatter and intraclass correlation of the log response over the 42 condition cells, and grouped cross-validated RMSE of a log-linear Froude model, for both the event velocity and the legacy one. On all 123 runs the event definition cuts the replicate scatter of the log response from 0.364 to 0.201 and raises the intraclass correlation from 0.174 to 0.516, which removes the need for the exclusion rule previously applied to two runs.

```powershell
python wind-tunnel/scripts/extract_collapse_events.py
python wind-tunnel/scripts/extract_collapse_events.py --root "E:\data\Processed" --out results
```

Defaults are `processed/summary_results_extracted` for the input and `processed/collapse_events` for the output. Requires numpy, pandas and matplotlib.

### `hill_climb_collapse.py`

Fits a dimensionless correlation to the event-based critical velocity. A log-linear model in the critical Froude number, a hill climb with add and drop moves over the candidate groups plus a per-material-intercept move, scored by grouped cross-validated RMSE with folds over the 42 condition cells, accepting a move only above a 0.5 per cent gain. Coefficient intervals come from a cluster bootstrap over the same cells, and an oracle benchmark sets the ceiling any condition-level correlation can reach.

The converged form on all 123 runs is `Fr_c = 0.193 (A0/H0^2)^0.330 ((dU/dt)_c/g')^-0.0847`, a 9.0 per cent gain over a constant with a factor-1.22 prediction band, and no material separation once the measured shape is included. It must be quoted with its ceiling: 85 per cent of the variance of ln Fr_c is replicate scatter within a single condition cell, so this is a shape correlation rather than a material-and-diameter law. `docs/analysis_pipeline.md` gives the full statement.

Groups containing the response, `Re_D` and the velocity-based cohesion group, are written to the dataset and marked ENDOGENOUS but excluded from the hill climb.

```powershell
python wind-tunnel/scripts/hill_climb_collapse.py
```

Defaults are `processed/collapse_events` for the input and `processed/hill_climb` for the output, overridable with `HILLCLIMB_DATA_DIR` and `HILLCLIMB_RES_DIR`. Requires numpy, pandas, scipy and matplotlib.

### `fit_froude_correlation.py`

Reproduces Equation 4 of the ROH 2026 manuscript and redraws Figure 5. Independent of the two collapse-event scripts: it reads `manuscript/dimensionless_dataset_cld.csv` for the geometry and `manuscript/forces_bulk_density_corrected.csv` for the bulk densities, and fits on the 121-run cessation basis the manuscript reports.

The response is the standard Froude number `Fr_c = U_c,rep / sqrt(g D)`, built only from measured quantities. The densimetric form `U_c / sqrt(g' D)` is printed alongside it because several diagnostics are stated on that basis. The two differ by a factor constant within a material, so the exponents and every residual are identical and only the material constants change; both are printed so that the difference in apparent R-squared cannot be mistaken for a better fit.

```powershell
python wind-tunnel/scripts/fit_froude_correlation.py
python wind-tunnel/scripts/fit_froude_correlation.py --no-manuscript-figure
```

Writes `processed/froude_correlation/` and, unless the flag is given, overwrites `manuscript/fig5_froude.png`. Requires numpy, pandas and matplotlib.

## Requirements

Install the required Python packages with:

```bash
pip install -r requirements.txt
```

## Notes About DLL Files

The TIS DLL files are vendor binaries and are ignored by `.gitignore`. Keep them locally on the acquisition computer, normally in the same folder used by `TIS_CAMERA_DIR`. Do not publish them unless the vendor license explicitly allows redistribution.

## Typical Run Order

```powershell
python scripts/tis_camera_recorder.py
python scripts/geometry_setup.py
python scripts/process_dust_pile_from_geometry.py
python scripts/compute_pile_forces_angle_based.py
python scripts/build_experiment_master.py
python scripts/extract_collapse_events.py
python scripts/hill_climb_collapse.py
python scripts/fit_froude_correlation.py
```

The first command is only needed when acquiring new images. The geometry script is normally run once per experiment set. The processing and post-processing scripts can be rerun whenever detection settings or analysis assumptions are changed.
