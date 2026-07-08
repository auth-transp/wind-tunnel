#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TIS camera recorder for TIFF frame sequences.

The script records one or two The Imaging Source cameras and saves each frame as
a TIFF image. It was used to acquire wind-tunnel image sequences for the dust
resuspension experiments.

Recording is split into two phases:
    - Phase 1: sparse saving at 1 FPS to reduce storage during the early period.
    - Phase 2: full camera FPS near the expected pile movement.

Each camera output folder also receives a frame_timestamps.csv file with the
filename, elapsed time and phase label for every saved frame.
"""

import sys, os, ctypes, time, datetime, threading, csv
import numpy as np

# ── Setup ─────────────────────────────────────────────────────────────────────
CAMERA_DIR = os.environ.get("TIS_CAMERA_DIR", r"D:\Thesis\Camera")
if CAMERA_DIR not in sys.path:
    sys.path.insert(0, CAMERA_DIR)
os.add_dll_directory(CAMERA_DIR)

import tisgrabber as tis

ic = ctypes.cdll.LoadLibrary(os.path.join(CAMERA_DIR, "tisgrabber_x64.dll"))
tis.declareFunctions(ic)
ic.IC_InitLibrary(0)

import cv2

# ── Configuration ─────────────────────────────────────────────────────────────
OUTPUT_DIR = os.environ.get("CAMERA_OUTPUT_DIR", r"D:\Thesis\Camera\recordings")

# Camera resolution used in the wind-tunnel recordings.
CAMERA_1_WIDTH  = 1280
CAMERA_1_HEIGHT = 960
CAMERA_2_WIDTH  = 1280
CAMERA_2_HEIGHT = 960


# ── State ─────────────────────────────────────────────────────────────────────
class CameraState:
    def __init__(self, cam_id, width, height):
        self.cam_id      = cam_id
        self.width       = width
        self.height      = height
        self.lock        = threading.Lock()
        self.frame       = None
        self.frame_count = 0
        self.frames_dir  = None
        self.dev_name    = None
        self.exposure    = None
        # Per-camera throttle tracker for Phase 1
        self.last_saved_time = -1.0
        # Timestamp CSV writer, opened at recording start and closed at stop.
        self._ts_file   = None
        self._ts_writer = None

    def open_timestamp_log(self):
        """Open the per-camera frame_timestamps.csv for incremental writing."""
        ts_path = os.path.join(self.frames_dir, "frame_timestamps.csv")
        self._ts_file   = open(ts_path, "w", newline="", buffering=1)  # line-buffered
        self._ts_writer = csv.writer(self._ts_file)
        self._ts_writer.writerow(["filename", "elapsed_sec", "phase"])

    def log_timestamp(self, filename, elapsed_sec, phase_label):
        """Append one row to the timestamp log (call inside self.lock)."""
        if self._ts_writer is not None:
            self._ts_writer.writerow([filename, f"{elapsed_sec:.6f}", phase_label])

    def close_timestamp_log(self):
        if self._ts_file is not None:
            self._ts_file.flush()
            self._ts_file.close()
            self._ts_file   = None
            self._ts_writer = None


cam1 = CameraState(1, CAMERA_1_WIDTH, CAMERA_1_HEIGHT)
cam2 = CameraState(2, CAMERA_2_WIDTH, CAMERA_2_HEIGHT)

recording       = False
rec_start       = None
log_events      = []
wind_marks      = []
camera_fps      = None
phase_split_pct = 80.0
duration        = None


def parse_exposure(val):
    val = val.strip()
    if val == "-1":
        return -1.0
    if "/" in val:
        parts = val.split("/")
        return float(parts[0]) / float(parts[1])
    f = float(val)
    if f > 1.0:
        return 1.0 / f
    return f


def ask_settings(hGrabbers):
    global camera_fps, phase_split_pct, duration

    print("=" * 50)
    print("   TIS Camera Recorder - TIFF Output")
    print(f"   {len(hGrabbers)} camera(s) detected")
    print("=" * 50)

    print("\n  ── FRAME RATE ──")
    print("  Common values: 30, 60, 120")
    while True:
        try:
            val = input("  Camera FPS: ").strip()
            camera_fps = float(val)
            if 0 < camera_fps <= 200:
                break
            print("  Must be between 1-200")
        except ValueError:
            print("  Invalid.")

    exposures = []
    exp_min = ctypes.c_float()
    exp_max = ctypes.c_float()

    for hGrabber, cam_state in hGrabbers:
        print(f"\n  ── CAMERA {cam_state.cam_id}: {cam_state.dev_name} ──")
        result = ic.IC_GetPropertyAbsoluteValueRange(
            hGrabber, tis.T("Exposure"), tis.T("Value"),
            ctypes.byref(exp_min), ctypes.byref(exp_max)
        )
        if result == tis.IC_SUCCESS:
            mn = exp_min.value
            mx = exp_max.value
            print(f"  Range: 1/{int(round(1/mn))} to {mx}s")
        else:
            mn, mx = None, None

        print("  Enter: 1/5000  or  0.0002  or  5000  or  -1 (auto)")
        while True:
            try:
                val = input(f"  Cam{cam_state.cam_id} Exposure: ").strip()
                exposure = parse_exposure(val)
                if exposure != -1 and mn is not None:
                    exposure = max(mn, min(mx, exposure))
                break
            except (ValueError, ZeroDivisionError):
                print("  Invalid.")
        exposures.append(exposure)

    print("\n  ── DURATION ──")
    print("  Enter: 120  or  2:30")
    while True:
        try:
            val = input("  Duration: ").strip()
            if ":" in val:
                parts = val.split(":")
                duration = int(parts[0]) * 60 + int(parts[1])
            else:
                duration = float(val)
            if duration > 0:
                break
        except (ValueError, IndexError):
            pass
        print("  Invalid.")

    print("\n  ── TWO-PHASE RECORDING ──")
    print("  Phase 1: saves 1 FPS  (sparse, low storage)")
    print("  Phase 2: saves full camera FPS")
    print("  Enter the % of total duration at which Phase 2 begins.")
    print("  Example: 80  → Phase 2 starts at 80% of duration")
    while True:
        try:
            val = input("  Switch to full FPS at % of duration [80]: ").strip()
            if val == "":
                phase_split_pct = 80.0
            else:
                phase_split_pct = float(val)
            if 0 < phase_split_pct < 100:
                break
            print("  Must be between 1 and 99.")
        except ValueError:
            print("  Invalid.")

    phase_switch_sec = duration * phase_split_pct / 100.0
    remaining_sec    = duration - phase_switch_sec

    print("\n  ── Summary ────────────────────────────")
    print(f"  FPS           : {camera_fps}")
    print(f"  Format        : TIFF (lossless)")

    for i, (_, cam_state) in enumerate(hGrabbers):
        exp = exposures[i]
        if exp == -1:
            print(f"  Cam{cam_state.cam_id} Exposure : AUTO")
        else:
            denom = int(round(1 / exp)) if exp > 0 else "?"
            print(f"  Cam{cam_state.cam_id} Exposure : 1/{denom}  ({exp:.6f}s)")

    mins, secs = divmod(int(duration), 60)
    print(f"  Duration      : {mins}m {secs:02d}s")

    pm, ps = divmod(int(phase_switch_sec), 60)
    print(f"  Phase 1       : 0:00 → {pm}:{ps:02d}  @ 1 FPS  ({phase_split_pct:.0f}% of time)")
    print(f"  Phase 2       : {pm}:{ps:02d} → end    @ {camera_fps:.0f} FPS")

    phase1_frames = int(1.0 * phase_switch_sec)
    phase2_frames = int(camera_fps * remaining_sec)
    total_frames  = phase1_frames + phase2_frames

    for _, cam_state in hGrabbers:
        est_mb = (cam_state.width * cam_state.height * 3 * total_frames) / (1024 * 1024)
        print(f"  Est. frames Cam{cam_state.cam_id}: {total_frames}  "
              f"(P1: {phase1_frames} + P2: {phase2_frames})  (~{est_mb:.0f} MB)")
    print("  ────────────────────────────────────────\n")

    return exposures, duration


def overlay_info(frame, cam_id, elapsed):
    global wind_marks, duration, phase_split_pct

    mins, secs = divmod(int(elapsed), 60)
    millis = int((elapsed - int(elapsed)) * 1000)

    phase_switch_sec = duration * phase_split_pct / 100.0 if duration else 0
    phase_label = "P2" if elapsed >= phase_switch_sec else "P1"

    time_str = f"Cam{cam_id}  {mins:02d}:{secs:02d}.{millis:03d}  [{phase_label}]"

    cv2.putText(frame, time_str, (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2, cv2.LINE_AA)

    y_offset = 70
    for wind_time in wind_marks:
        if 0 <= elapsed - wind_time <= 3.0:
            wm, ws = divmod(int(wind_time), 60)
            cv2.putText(frame, f"WIND @ {wm:02d}:{ws:02d}", (10, y_offset),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 255), 2, cv2.LINE_AA)
            y_offset += 35

    return frame


def make_frame_callback(cam_state):
    def callback(hGrabber, pBuffer, framenumber, pData):
        global recording, rec_start, duration, phase_split_pct, camera_fps

        if not recording or not cam_state.frames_dir:
            return
        try:
            elapsed = time.time() - rec_start if rec_start else 0.0

            # ── Two-phase save throttle ────────────────────────────────────────
            phase_switch_sec = duration * phase_split_pct / 100.0

            if elapsed < phase_switch_sec:
                # Phase 1: save at 1 FPS
                if elapsed - cam_state.last_saved_time < 1.0:
                    return
                phase_label = "P1"
            else:
                phase_label = "P2"

            # ── Grab image ────────────────────────────────────────────────────
            w_c = ctypes.c_long()
            h_c = ctypes.c_long()
            b_c = ctypes.c_int()
            f_c = ctypes.c_int()
            ic.IC_GetImageDescription(hGrabber,
                                      ctypes.byref(w_c), ctypes.byref(h_c),
                                      ctypes.byref(b_c), ctypes.byref(f_c))
            w, h, b = w_c.value, h_c.value, b_c.value // 8
            ptr = ic.IC_GetImagePtr(hGrabber)
            if not ptr:
                return

            arr = np.ctypeslib.as_array(
                ctypes.cast(ptr, ctypes.POINTER(ctypes.c_ubyte)),
                shape=(h, w, b)).copy()
            arr = np.flipud(arr)
            frame = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR if b == 4 else
                                       cv2.COLOR_RGB2BGR  if b == 3 else
                                       cv2.COLOR_GRAY2BGR)

            frame = overlay_info(frame, cam_state.cam_id, elapsed)

            with cam_state.lock:
                cam_state.frame = frame
                fname      = f"{cam_state.frame_count:06d}.tiff"
                frame_path = os.path.join(cam_state.frames_dir, fname)
                cv2.imwrite(frame_path, frame, [cv2.IMWRITE_TIFF_COMPRESSION, 1])

                # FIX: log exact elapsed time for this frame
                cam_state.log_timestamp(fname, elapsed, phase_label)

                cam_state.frame_count    += 1
                cam_state.last_saved_time = elapsed

        except Exception as e:
            print(f"[WARN] Cam{cam_state.cam_id}: {e}")
    return callback


def save_combined_log(log_path, duration, ts, active_cams):
    global log_events, wind_marks, camera_fps, phase_split_pct

    elapsed_total = time.time() - rec_start if rec_start else 0.0
    log_events.append((elapsed_total, "RECORDING_STOPPED"))

    phase_switch_sec = duration * phase_split_pct / 100.0

    with open(log_path, "w") as f:
        f.write("TIS Camera Recording Log\n")
        f.write("=" * 50 + "\n")
        f.write(f"Date         : {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"FPS          : {camera_fps}\n")
        f.write(f"Format       : TIFF (LZW compression)\n")
        f.write(f"Cameras      : {len(active_cams)}\n")
        f.write(f"Phase 1      : 0s → {phase_switch_sec:.1f}s  @ 1 FPS  ({phase_split_pct:.0f}%)\n")
        f.write(f"Phase 2      : {phase_switch_sec:.1f}s → end  @ {camera_fps} FPS\n\n")

        for cam_state in active_cams:
            exp = cam_state.exposure
            exp_str = "AUTO" if exp == -1 else f"1/{int(round(1/exp))} ({exp:.6f}s)"
            f.write(f"Camera {cam_state.cam_id}     : {cam_state.dev_name}  {cam_state.width}x{cam_state.height}\n")
            f.write(f"  Exposure   : {exp_str}\n")
            f.write(f"  Frames dir : cam{cam_state.cam_id}_frames_{ts}\\\n")
            f.write(f"  Frame count: {cam_state.frame_count}\n")
            f.write(f"  Timestamps : cam{cam_state.cam_id}_frames_{ts}\\frame_timestamps.csv\n")

        f.write(f"\nDuration     : {str(datetime.timedelta(seconds=int(elapsed_total)))}\n")
        f.write(f"Wind marks   : {len(wind_marks)}\n\n")

        f.write(f"{'Elapsed (s)':<14} {'Timestamp':<12} Event\n")
        f.write(f"{'-'*14} {'-'*12} {'-'*30}\n")
        for evt_time, evt_label in log_events:
            ts_str = str(datetime.timedelta(seconds=int(evt_time)))
            f.write(f"{evt_time:<14.2f} {ts_str:<12} {evt_label}\n")


def main():
    global recording, rec_start, log_events, wind_marks, camera_fps, duration

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    dev_count = ic.IC_GetDeviceCount()
    if dev_count < 1:
        print("[ERROR] No cameras found.")
        sys.exit(1)
    if dev_count > 2:
        print(f"[INFO] Found {dev_count} cameras, using first 2.")
        dev_count = 2

    num_cams = min(dev_count, 2)
    print(f"\n[INFO] Found {dev_count} camera(s), using {num_cams}")

    all_cam_states = [cam1, cam2]
    active_cams = all_cam_states[:num_cams]

    hGrabbers_raw = []
    for i, cam_state in enumerate(active_cams):
        hG = ic.IC_CreateGrabber()
        cam_state.dev_name = ic.IC_GetDevice(i).decode("utf-8")
        print(f"  Camera {cam_state.cam_id}: {cam_state.dev_name}  ({cam_state.width}x{cam_state.height})")
        ic.IC_OpenVideoCaptureDevice(hG, tis.T(cam_state.dev_name))
        if not ic.IC_IsDevValid(hG):
            print(f"[ERROR] Could not open Camera {cam_state.cam_id}.")
            sys.exit(1)
        hGrabbers_raw.append(hG)

    hGrabbers = list(zip(hGrabbers_raw, active_cams))

    exposures, duration = ask_settings(hGrabbers)

    for i, (hG, cam_state) in enumerate(hGrabbers):
        cam_state.exposure = exposures[i]
        ic.IC_SetVideoFormat(hG, tis.T(f"RGB32 ({cam_state.width}x{cam_state.height})"))
        ic.IC_SetFrameRate(hG, ctypes.c_float(camera_fps))
        ic.IC_SetFormat(hG, ctypes.c_int(tis.SinkFormats.RGB32.value))

        exp = exposures[i]
        if exp == -1:
            ic.IC_SetPropertySwitch(hG, tis.T("Exposure"), tis.T("Auto"), 1)
            print(f"[INFO] Cam{cam_state.cam_id} Exposure: AUTO")
        else:
            ic.IC_SetPropertySwitch(hG, tis.T("Exposure"), tis.T("Auto"), 0)
            ic.IC_SetPropertyAbsoluteValue(hG, tis.T("Exposure"), tis.T("Value"), ctypes.c_float(exp))
            denom = int(round(1 / exp)) if exp > 0 else "?"
            print(f"[INFO] Cam{cam_state.cam_id} Exposure: 1/{denom} ({exp:.6f}s)")

    callbacks = []
    for hG, cam_state in hGrabbers:
        cb = ic.FRAMEREADYCALLBACK(make_frame_callback(cam_state))
        callbacks.append(cb)
        ic.IC_SetFrameReadyCallback(hG, cb, None)
        ic.IC_SetContinuousMode(hG, 0)
        ic.IC_StartLive(hG, 0)

    phase_switch_sec = duration * phase_split_pct / 100.0
    pm, ps = divmod(int(phase_switch_sec), 60)
    mins, secs = divmod(int(duration), 60)

    print(f"[INFO] {num_cams} camera(s) live at {camera_fps} FPS")
    print(f"[INFO] Phase 1: 1 FPS  until {pm}:{ps:02d}")
    print(f"[INFO] Phase 2: {camera_fps:.0f} FPS after {pm}:{ps:02d}")
    print(f"[INFO] Auto-stops after {mins}m {secs:02d}s")
    print(f"[INFO] Output: {OUTPUT_DIR}\n")
    print("  R - Start recording")
    print("  W - Mark wind")
    print("  Q - Stop and quit\n")

    import msvcrt

    log_path = None
    ts = None

    try:
        while True:
            if recording and rec_start is not None:
                if time.time() - rec_start >= duration:
                    print(f"\n[INFO] Duration reached - stopping.")
                    break

            if msvcrt.kbhit():
                key = msvcrt.getwch().lower()

                if key == 'r':
                    if not recording:
                        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")

                        for cam_state in active_cams:
                            cam_state.frames_dir = os.path.join(OUTPUT_DIR, f"cam{cam_state.cam_id}_frames_{ts}")
                            os.makedirs(cam_state.frames_dir, exist_ok=True)
                            cam_state.frame_count    = 0
                            cam_state.last_saved_time = -1.0
                            # FIX: open the timestamp CSV before recording starts
                            cam_state.open_timestamp_log()

                        log_path   = os.path.join(OUTPUT_DIR, f"recording_{ts}_log.txt")
                        rec_start  = time.time()
                        log_events = [(0.0, "RECORDING_STARTED")]
                        wind_marks = []
                        recording  = True

                        pm, ps = divmod(int(phase_switch_sec), 60)
                        print(f"[REC]  Recording started")
                        print(f"       Phase 1: 1 FPS  → Phase 2: {camera_fps:.0f} FPS at {pm}:{ps:02d}")
                        for cam_state in active_cams:
                            print(f"       Frames → {cam_state.frames_dir}")
                            print(f"       Timestamps → {cam_state.frames_dir}\\frame_timestamps.csv")
                        mins, secs = divmod(int(duration), 60)
                        print(f"       Auto-stops in {mins}m {secs:02d}s")

                    else:
                        remaining = duration - (time.time() - rec_start)
                        rm, rs = divmod(int(remaining), 60)
                        elapsed = time.time() - rec_start
                        phase = "Phase 2 (full FPS)" if elapsed >= phase_switch_sec else "Phase 1 (1 FPS)"
                        print(f"[INFO] Recording [{phase}]. {rm}m {rs:02d}s remaining.")

                elif key == 'w':
                    if recording and rec_start is not None:
                        elapsed = time.time() - rec_start
                        wind_marks.append(elapsed)
                        log_events.append((elapsed, f"WIND_START_{len(wind_marks)}"))
                        ts_str = str(datetime.timedelta(seconds=int(elapsed)))
                        print(f"[WIND] #{len(wind_marks)} at {ts_str} ({elapsed:.2f}s)")
                    else:
                        print("[INFO] Not recording.")

                elif key == 'q':
                    break

            time.sleep(0.05)

    finally:
        if recording:
            recording = False
            time.sleep(0.2)

            # FIX: close timestamp CSVs before reporting
            for cam_state in active_cams:
                cam_state.close_timestamp_log()

            for cam_state in active_cams:
                print(f"[SAVE] Cam{cam_state.cam_id}: {cam_state.frame_count} TIFF frames → {cam_state.frames_dir}")
                print(f"       Timestamps → {cam_state.frames_dir}\\frame_timestamps.csv")

            save_combined_log(log_path, duration, ts, active_cams)
            print(f"[SAVE] Log  → {log_path}")

        for hG, _ in hGrabbers:
            ic.IC_StopLive(hG)
            ic.IC_ReleaseGrabber(ctypes.pointer(hG))

        print("[INFO] Done.")


if __name__ == "__main__":
    main()