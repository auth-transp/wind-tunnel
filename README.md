# Wind-Tunnel Dust Pile Analysis Scripts

This folder contains two post-processing scripts used after the image-analysis stage of the thesis workflow. They convert frame-by-frame dust pile measurements into force estimates and then into a compact experiment-level master table.

The scripts are intended to be placed in a GitHub repository as part of the thesis code archive. They do not contain raw experimental data.

## Scripts

| Script | Purpose |
|---|---|
| `scripts/compute_pile_forces_angle_based.py` | Reads each processed experiment summary and calculates pile geometry, estimated mass, contact area, drag force, maximum static friction force, and drag-to-friction ratio. |
| `scripts/build_experiment_master.py` | Reads the force-processed summary files and collapses each experiment into one row for plotting, comparison, and nondimensional analysis. |

## Processing Order

1. Run the image-analysis script that creates `summary_canny_outermost_column.csv` for each experiment.
2. Run `compute_pile_forces_angle_based.py`.
3. Run `build_experiment_master.py`.
4. Use the produced master CSV for thesis plots and nondimensional analysis.

## Expected Folder Structure

The scripts expect the processed experiment folders to follow this pattern:

```text
Processed/
  results_exp_b_1_5_1/
    method_canny_outermost_column_INTENSITYRISE_STRICT_TEMPORAL_LOCK_NO_REFRESH/
      summary_canny_outermost_column.csv
```

After `compute_pile_forces_angle_based.py` runs, each method folder receives a file like:

```text
summary_results_exp_b_1_5_1.csv
```

After `build_experiment_master.py` runs, the output folder receives:

```text
00_fast_experiment_master.csv
00_fast_per_frame_light.csv
00_fast_run_summary.txt
```

## Configuration

At the top of each script, update:

```python
BASE_OUT_DIR = Path(r"E:\Ioannidou_Camera_recordings\Camera\Processed")
```

so it points to the folder that contains the processed experiment results.

## Requirements

Install the Python packages with:

```bash
pip install -r requirements.txt
```

## Notes

- The force script uses the initial experiment ID format, for example `exp_b_1_5_3`.
- The real loading used in the master table is the estimated pile mass remaining on the pipe, not the nominal mass originally added with the funnel.
- The critical point is defined as the frame with the largest cumulative height loss from the initial pile height.
