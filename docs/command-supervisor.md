# Command supervisor prototype

The dashboard, keyboard and controller now send human intent to a supervisor.
Future planner and scanner nodes have separate input topics. No autonomous
planner or exploration flight is started by this update.

## Local distance and scan preview

The indoor metric profile now runs a dedicated latest-frame depth worker. A
lower-priority worker adds matching object/structure labels and a rolling 3D
occupancy grid. This grid uses camera-right, camera-forward and camera-up axes;
it is not gravity-verified or accumulated into a world map. Each new frame
replaces the previous evidence. Unknown cells remain blocked. Costs discourage
wall proximity and overhead obstacles; suggested viewpoints must be in observed
free candidate cells. These are suggestions, not collision-checked paths.

The scan node publishes `/tello/local_occupancy` and `/tello/scan_status`, and
preview-only zero movement on `/tello/scan_intent`. The supervisor rejects
preview-only intents even if its other prerequisites are met.

Use the dashboard's distance test with a flat wall at a tape-measured distance
from the camera. It collects fresh, unique frames and reports error and latency.
Testing never automatically validates clearance or unlocks flight. Start with
several distances and lighting conditions, then test stopping distance separately.
People remain dynamic local obstacles; persistent reconstruction excludes their
matching masks. Door proposals do not grant permission to fly through a doorway.

The default depth input target remains 266. An isolated Intel CPU test on three
saved frames took about 0.34–0.36 seconds per frame at 266 versus 0.19–0.20 at
196, but changing resolution also changed distance estimates substantially.
These timings are not distance accuracy results or full-system performance.
Apple Silicon performance still needs a test on that hardware.

```mermaid
flowchart LR
  H[Dashboard: keyboard/controller] -->|manual_intent| S[Command supervisor]
  P[Future path planner] -->|autonomy_intent| S
  E[Future room scanner] -->|scan_intent| S
  V[YOLO and depth workers] --> B[ROS evidence bridge]
  C[Camera and SLAM status] --> B
  B -->|avoidance_observation| S
  D[Driver status] --> S
  S -->|supervised manual_control| D
  S -->|status and cancel| P
  S -->|status and cancel| E
```

## What it does

- Human movement, a held controller enable button, or manual actions cancel
  autonomy. Releasing the controls does not resume the old command. The operator
  must explicitly enable/resume the selected input, with a new fresh plan.
- Manual Land and Stop take priority over arming and autonomous movement.
- Forward input stops for a detected person in the forward corridor, close
  validated range, missing/stale camera or object/depth evidence, or unvalidated
  distance. A stopped manual forward input must be released before reapplying.
- The target is 0.9144 m (three feet), with an additional 0.25 m stopping margin
  and 0.10 m release hysteresis. Physical stopping clearance is NOT validated.
- Assisted forward input is capped at 10 RC units and native fast mode is not
  requested. Autonomous input is limited to slow forward movement and yaw;
  blind side/back/vertical autonomous commands stop autonomy.
- Autonomy additionally needs a focused active dashboard, fresh airborne driver
  status, battery above 40%, no driver descent assistance, fresh tracking,
  fresh selected commands and validated forward clearance. A failure requires
  an explicit resume. There is no automatic restart after tracking recovers.
- Only supervised commands are accepted by the hardware driver. If the
  supervisor stops publishing, existing driver input timeout neutralizes sticks
  after about 0.35 seconds and requests landing after two seconds without input.
  Driver telemetry-loss and battery protections remain independent.

## Current sensor limitation

MiDaS and the relative Depth Anything profile do not provide metre distances.
The indoor metric model also produces estimates that have not been validated
for flight clearance. The evidence bridge therefore reports `range_validated:
false` for all current model profiles. With avoidance active, forward input
will be blocked. This is intentional; the UI must not claim three-foot protection
from relative or unvalidated depth. A calibrated range/depth source, validated
camera geometry, and measured stopping-distance tests are still needed.

YOLO person detections intersecting the central forward corridor stop forward
input at any distance for now. A missed detection is not proof of clearance.
Depth geometry, not object class labels, is needed for walls and unrecognized
objects. The sampled image corridor cannot prove clearance around the complete
drone body, thin wires, sides or rear. This is not a certified safety controller.

Horizontal surfaces are not automatically cleared as landing spots. A table
edge is still an obstacle. Manual Land remains available and the onboard landing
sequence is not blocked; automatic landing-site validation is not implemented.

## Dashboard controls

The flight dashboard shows the supervisor state, selected source, final RC
output, distance-validation status and why a request was blocked.

**Pause obstacle avoidance (manual only)** first clears current movement and
stops autonomy, then bypasses the forward avoidance filter. A red banner remains
visible. It does not disable manual priority, source freshness, arming checks,
driver watchdogs or battery protection. Releasing/reapplying forward input is
required. Resuming avoidance never resumes autonomy automatically. Pause resets
to active at each supervisor launch.

**Enable / resume autonomy input** selects the future planner or scanner stream;
it cannot start either program or arm/take off the drone. It is rejected when
the prerequisites above are missing. Use the controller/keyboard for manual
arming, lift and landing. Recorded bag playback never publishes supervised
flight output or accepts these dashboard setting changes.

## ROS interfaces

All topics below use `std_msgs/msg/String` JSON, matching the existing project.
Inputs retain their original stamps; supervisor heartbeats do not keep stale
source commands alive. The supervisor runs at 20 Hz; the evidence bridge at 10 Hz.
This is not a hard real-time guarantee.

| Topic | Purpose |
| --- | --- |
| `/tello/manual_intent` | Dashboard intent, including `manual_override` |
| `/tello/autonomy_intent` | Future planner RC request |
| `/tello/scan_intent` | Future scanner RC request |
| `/tello/supervisor_settings` | Explicit operator pause/resume/source choice |
| `/tello/avoidance_observation` | Source-stamped camera, person, range and tracking evidence |
| `/tello/manual_control` | Supervisor output only; includes `supervised: true` |
| `/tello/supervisor_status` | Final command, priority and reasons |
| `/tello/autonomy_cancel` | Cancellation edge for future autonomous nodes |

Intent fields: `dry_run: false`, `sent_stamp_ns`, four integer `rc` values
`[side, forward, up, yaw]`, `input_fresh`, and optional `actions`. Only manual
input can request actions. Inputs expire after 0.35 seconds. ROS topics are
trusted local software interfaces, not authenticated security boundaries.

The recorder logs supervisor decisions, evidence, settings and all input streams.
The bag player excludes control topics; recorded commands are never executed.

## Checks completed locally

- Policy tests: priority, cancellation latching, delayed resume rejection,
  freshness, person stops, distance/coverage gates, hysteresis, pause semantics,
  missing tracking, battery checks and unsupported directions.
- Driver tests: unsupervised commands rejected, Stop/Land beats Arm, stale input
  neutralizes movement and then requests landing.
- Isolated ROS-domain demo with synthetic images and a mock driver: unknown
  range stops forward, manual pause permits forward, re-enabling stops it again,
  and manual arm/lift/land still pass through the supervisor.
- No physical autonomous flight or clearance test has been performed.

This follows the layered input/filter/output pattern used by
[Nav2 Collision Monitor](https://docs.nav2.org/rolling/configuration_and_development/configuration_guide/core_servers/collision_monitor/configuring_collision_monitor_node/),
but does not install Nav2 or inherit its sensor capabilities.
