# Height and surface-change monitoring

The native decoder exposes separate channels. This change does not reverse a
firmware altitude filter or recover unknown sensor inputs from reported height.

- Flight `height`: existing decoded altitude estimate, converted with the
  prototype's 0.1 m/raw-unit convention. Its sensor fusion is not exposed.
- MVO `pos_z`: visual-odometry local Z, with unverified alignment and drift.
- Log record 16: ToF-labelled signed distance, flag and counter. It can be decoded
  from preserved binary payloads even when older recordings did not name it.
  Its raw unit is unconfirmed. `-1` and nonpositive readings are not distances.
- Wall IDs 1–5: camera-height estimate from the marker pose and the configured
  1.361228 m centre height. This assumes an upright, vertical, untrimmed print
  with its paper bottom at 4 ft. ID 0 has no configured mounting height and
  cannot supply floor-relative height. Camera height differs from range-sensor
  or drone-centre height; no extrinsic offset is invented.

The dashboard displays these separately. Stale or invalid ToF is unavailable,
not zero clearance. Large raw changes are ambiguous candidates only: ascent,
descent, tilt, changing surfaces and invalid returns can all affect them.

For calibrated, tilt-compensated downward distance `r` and independently aligned
up-positive altitude `h`, the surface elevation change is:

`surface_change = (h_after - h_before) - (r_after - r_before)`

A negative result may indicate a lower surface. A climb increasing both `h` and
`r` equally should not be classified as a drop-off. The pure calculation remains
gated until range scale, camera/sensor offsets, attitude and independent altitude
are established. It never authorizes landing.

## Recorded evidence

The audit found 16,310 ToF records across 19 recording paths, 14,667 with positive
distance values. The unarmed December 12 marker-distance recording contained
1,642 records, all nonpositive. Raw/height ratios vary across flights; reported
height cannot serve as independent range calibration or prove a table edge.
No unidentified binary channel is labelled as barometric altitude.

Regenerate with ROS Python:

```sh
pixi run --manifest-path ~/Documents/tello-ros2/pixi.toml python scripts/audit_height_signals.py
```

Reports are in `.local/audits/height-signals/`. The raw streams remain unchanged.
The next data collection is a manual flight with stable wall-marker sightings
and raw ToF simultaneously available, so their scale and disagreement can be
checked. This does not require surveying every marker or enabling autonomy.

## Scripted sequence preview

`ros/mission_sequence.py` tests the proposed order: takeoff to 2 ft above launch,
find ID 0, connect it to launch, turn toward the room, check the path, short outward
step, establish floor, climb to scan height, scan, return above launch, manual
landing. It is not connected to command publishers. Missing confirmations pause
progress, manual takeover cancels it, and battery return needs a connected home.
RTH motion, automatic platform classification and object landing remain disabled.

The bedroom flight demonstrated positive ToF readings after the drone became nearly inverted. The live display now checks fresh native quaternion tilt and flags tilted/inverted readings as unsuitable for interpreting clearance below. This does not validate the range sensor alignment or enable landing.
