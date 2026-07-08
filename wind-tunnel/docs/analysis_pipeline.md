# Analysis Pipeline Overview

## 1. Force and Geometry Post-Processing

`compute_pile_forces_angle_based.py` reads the frame-by-frame pile outline summaries created by the image-analysis workflow. For each frame, it estimates the pile geometry using an elliptical-cone approximation.

The small semi-axis across the pipe is calculated from the measured angle of repose in the image-analysis summary:

```text
B = H / tan(theta_measured)
```

The large semi-axis along the pipe is calculated from an approximate material angle of repose:

```text
A = H / tan(theta_literature)
```

No fixed axis ratio is forced. The calculated `A/B` value is reported in the output so it can be inspected later.

The script then estimates:

- pile volume,
- mass remaining on the pipe,
- true curved pipe contact area,
- projected frontal area,
- pile weight,
- drag force,
- maximum static friction force,
- drag-to-friction ratio.

The output is written beside the original frame summary as:

```text
summary_results_<experiment_id>.csv
```

## 2. Experiment Master Table

`build_experiment_master.py` reads the force-processed summaries and reduces each experiment to one row. It keeps initial, final, maximum, minimum, and critical values for the main measured and calculated quantities.

The critical point is selected from the largest cumulative loss of pile height from the initial frame. If more than one frame has the same loss, the script keeps the one with the lower wind speed.

The main output is:

```text
00_fast_experiment_master.csv
```

This file is the recommended input for thesis-level plots, parameter comparisons, and nondimensional analysis.
