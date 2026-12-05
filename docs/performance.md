# Independent vision workers and ordered SLAM playback

## Lean live metric mode

Live sessions using indoor metric depth now automatically use one YOLO worker
(one CPU thread, capped at 4 FPS), metric depth and a separate geometry-only
occupancy worker. Stella, recording and supervision remain enabled. Duplicate
YOLO inference, SegFormer wall/door labels and the older floor-plan worker are
deferred to postprocessing. Recorded playback and room builds retain full labels.
Use `--live-perception full` to restore the previous live pipeline, or
`--live-perception lean` to reproduce the lean pipeline with a demo/recording.
No new weights, cloud processing or uploads are involved.

The Intel session recorded on December 5 had 2.51 seconds of depth inference
and 2.56 seconds of source age in its final saved snapshot. This exceeded the
0.75-second forward-evidence age limit. This is one snapshot, not an average.
The stationary 1–5 foot tests also overestimated distance at every reference.
These are separate latency and accuracy limitations. Keep both in the demo's
limitations: a speed optimization does not validate a three-foot safety zone.

The supervisor now displays forward readiness even without a forward command,
so neutral-stick status no longer hides an unvalidated/stale perception gate.
No physical automatic obstacle-stop or autonomous exploration test has passed.

An isolated synthetic-camera check of lean mode on this Intel Mac collected
17 depth outputs at input target 266, without SLAM or concurrent regression
tests. Inference averaged 1.61 seconds (0.77–4.25); source age averaged 1.69
seconds (0.79–4.45). These include startup/warm-up outputs and are not a
controlled before/after speed comparison. Even the fastest observed source age
exceeded the current 0.75-second gate. Raw local results are saved in
`.tmp/lean-clean-benchmark.json`. Apple Silicon has not been benchmarked here.

The earlier V4 path ran MiDaS and YOLO serially, limited results to 1 Hz, and refreshed the browser once per second. SLAM read the same overwritten latest-frame file, so it could miss intermediate images when busy. The new paths separate throughput from freshness.

## Full recording experiment

```sh
cd ~/Documents/robotics-group-drone-project
python3 start.py --reuse-existing --bag ~/Documents/tello-recordings/handheld_20261027_185127 --vision --slam-all-frames
```

`--vision` now defaults to two independent processes. YOLO segmentation/ByteTrack reads the latest frame and publishes its own view without waiting for depth. MiDaS reads its own latest frame and publishes a separate depth view. The browser refreshes the views independently. Models are unchanged and no new downloads are needed if existing model preparation passed. Each worker exposes device, inference/render/encoding/read times, input age, output age and observed output FPS. Initial model load/warm-up should be excluded when comparing sustained performance.

Segmentation defaults to a 15 FPS ceiling, not a promise of 15 FPS. MiDaS has its required 384x384 preprocessing; shrinking its input below the model's requirements is not supported. Faster browser refresh does not make inference faster. CPU/GPU contention, memory pressure, model size and unsupported accelerator operations can still limit throughput.

`--slam-all-frames` is **only for recorded ROS bags**. It rebuilds the small adapter against the existing Stella installation, then the bag reader appends every calibrated 320x240 BGR image in order to `runtime/live/slam-input.bin`. Stella reads sequentially at its own pace, using original image timestamps. It no longer discards old frames for this input. The latest-frame ROS/dashboard/V4 path remains independent. Progress shows processed and final expected frame counts; let it drain after playback finishes, until SLAM says finished. All frames being submitted does not guarantee successful tracking or map accuracy.

The temporary spool duplicates image data on disk, about 390 MiB for this recording, and is capped at 2 GiB per run. It is local, ignored by Git and replaced on the next launch. Exceeding the cap stops with an error rather than silently dropping frames. Live flight keeps latest-frame behavior; unbounded old-image backlogs would be inappropriate for live perception.

## Isolate stages

- `--vision --vision-mode objects-only --no-slam`: YOLO alone.
- `--vision --no-slam`: separate YOLO and depth, without SLAM contention.
- Omit `--vision`, keep `--slam-all-frames`: every recorded image through SLAM only.
- `--vision --vision-mode combined`: original V4 reference-ratio visualization, retained for comparison.

Use the same recording, playback rate and resolution for comparisons. The JSON files `vision-status.json`, `depth-status.json` and `slam-status.json` contain diagnostic counters/timings. Each image's own timestamp is shown; a fast YOLO result and an older depth result are not presented as a synchronized measurement.

## Optional Depth Anything depth model

`--vision --depth-model depth-anything` replaces MiDaS in the split-mode depth worker with Depth Anything V2 Small (`onnx-community/depth-anything-v2-small`, int8 ONNX, Apache-2.0) on ONNX Runtime CPU. YOLO, the dashboard and the combined V4 mode are unchanged; MiDaS stays the default.

```sh
python3 start.py --demo --no-slam --vision --depth-model depth-anything
```

Its runtime is in `requirements-portable.txt` (Apple Silicon, Linux/WSL2). ONNX Runtime 1.31 has no Intel macOS build, so the launcher rejects this option on Intel Macs. Model preparation (`bootstrap.py --vision`) downloads the weights online; normal runs load the cached file offline.

The input is 322x238, the nearest patch-aligned size to the 320x240 bridge frame; larger inputs only upscale the same pixels. CoreML was slower than CPU for this model, so it is not used; the depth worker's exact-frame YOLO pass still uses MPS. Output is still relative inverse depth, normalized per image for display, not meters. The floor-plan worker fits it to SLAM depth the same way as MiDaS.

On an 8GB M1, a 72-second recorded flight replayed with `--bag ... --slam-all-frames --vision` (SLAM, YOLO, depth and floor plan running together) gave:

| | Depth Anything | MiDaS (MPS) |
|---|---|---|
| Depth output rate | 5.7 FPS (0.12 s inference) | 2.4 FPS (0.29 s) |
| Freshest-frame YOLO rate | 13.1 FPS | 9.8 FPS |
| Saved depth frames fitting SLAM depth | 119 of 119 with SLAM data, median error 3.2% | 48 of 70, median error 4.4% |

One recording, one laptop; SLAM varies between runs. A fitted depth relationship is still not a measured distance.

## Obstacle-detection scope

Current YOLO weights segment learned object categories; they do not identify every possible obstacle, wall, wire or transparent surface. MiDaS is relative depth, not calibrated clearance. The split views do not compute object distances or fuse asynchronous depth with masks. Neither path sends flight commands. Reliable avoidance requires separate evaluation of latency, missed obstacles, depth/pose uncertainty, stopping distance and failure behavior before connecting perception to control.

Next optimization decisions should follow sustained per-stage timings: lighter models, verified accelerator/export backends, reduced inference frequency, or a faster worker machine. The architecture change removes unnecessary waiting between models; it cannot guarantee either heavy model runs at camera speed.

## Initial measured result

On the Intel Mac, the handheld recording was stress-tested at 4x playback with both independent models and ordered SLAM. Every one of the 1,774 recorded images was submitted to Stella and the processed/expected counters matched at completion. Both model views generated output and the test shut down automatically.

There were 69 YOLO and 7 depth output samples. Excluding the first output from each model, median model times were 0.316 seconds for YOLO and 5.008 seconds for MiDaS. This is a limited accelerated-playback test with shared CPU load, not a claim of real-time obstacle detection or a controlled comparison to prior 1x runs. It confirms that depth is still a bottleneck while YOLO can update independently. Nineteen source/launcher tests passed. Next, repeat at 1x with each worker isolated, then select a smaller depth model or optimized backend based on those measurements.
# Sharp preview and lightweight objects

Live Tello preview uses a separate JPEG-compressed 640x480 ROS topic,
`/tello/preview/compressed`. Calibrated SLAM and inference inputs remain
320x240; existing recordings retain their original resolution. This changes
preview detail without increasing raw-image ROS traffic.

The independent objects worker uses `yolo11n-seg.pt` and reads only the latest
frame, rejecting inputs older than 350 ms at processing start. Inference time
still adds latency; this is experimental perception, not verified collision
avoidance. Nano may miss objects the larger model detected.

Before disconnecting internet, cache the new model:

```sh
cd ~/Documents/robotics-group-drone-project
vision/.venv/bin/python vision/prepare_yolo.py
```
