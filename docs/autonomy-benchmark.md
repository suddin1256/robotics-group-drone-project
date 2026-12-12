# Local Tello replay benchmark

Run without connecting the drone:

```sh
vision/.venv/bin/python scripts/benchmark_autonomy.py --frames 6 --stress
```

Results are saved in `.local/benchmarks/autonomy/report.md` and `report.json`.
Use `--frames 30` for a larger sample, or omit `--stress` for recorded images only.
The same command runs on Intel and Apple Silicon with the project's prepared
vision environment; it reports the actual CPU/MPS device. It uses installed
weights offline and does not change flight settings or upload recordings.

The benchmark samples saved source images from three recent processed sessions.
It tests metric indoor depth at 196/266/518, YOLO Nano segmentation at 320/416,
and YOLO Small segmentation at 320. It measures ORB feature extraction at two
resolutions; this is not an ORB-SLAM versus Stella comparison. Increasing a
320×240 source image to 640 does not recover missing detail.

Stress cases add blur and JPEG degradation to the same images. Per-frame range
and detection results are saved for review; neither agreement nor object counts
establishes accuracy. Archived telemetry supplies phase, association-age and
saved-frame interval context, not independent ground truth.

The scheduling simulation estimates latest-frame serial processing, person
freshness, depth freshness and stopped rescan time. Two real combined serial
pipelines also run on this machine. Full SLAM, ROS, dashboard rendering, camera
transport and physical dynamics are absent. These results cannot establish
collision avoidance, stopping distance, return-home accuracy or map completeness.

Choose a timing candidate first, then run the complete pipeline in recorded-data
replay to check contention. For an accuracy comparison, use measured-distance
frames and labelled people/obstacles held out from tuning. No timing score
automatically authorizes flight or switches the application's models.

Tello's advertised camera specification is HD720P30:
[manufacturer specifications](https://www.ryzerobotics.com/tello/specs).
The saved input dimensions and timings in the report describe this project's
actual bridge, rather than assuming advertised camera output reaches the models.
