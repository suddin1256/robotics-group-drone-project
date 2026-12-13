# Update log

## GitHub checks fix

- Install the geometry and marker test dependencies in the source-check jobs.
- Run all platform checks even if another platform fails.
- The Apple Silicon vision installation, dependency check and Python tests passed on GitHub's ARM runner.

## Checkpoint 4 wrap-up

- Split the dashboard into tabs so controls, vision, maps and telemetry are easier to find.
- Added printed markers to help room mapping and positioning during VSLAM tracking loss.
- Added return-direction previews and tested recovery with recorded flights.
- Fixed a marker preview startup crash and upside-down room views when floor detection fails.
- Continued autonomy testing. Automatic room scanning, return home and landing are still disabled because the tests are not reliable enough.
- Checked Apple Silicon package support and added a marker import check to setup and updates.
- Included printable home and wall markers. Recordings and personal room data stay local.

## December 12, 2026 — Marker teaching (local)

- Added read-only marker positioning recovery during SLAM loss and replayed the newest bedroom flight.

- Organized the flight dashboard into Manual Control, Vision, Maps and Telemetry tabs.
- Kept Hover and Land visible and stopped manual input when leaving its tab.

- Added marker-assisted room scale, floor orientation and checked map alignment.
- Added marker anchors to the 3D room view and rebuilt the bedroom capture.
- Added a read-only return-direction preview; automatic return and landing remain disabled.

- Audited the bedroom teaching flight and re-detected all five installed IDs from its recorded 640x480 preview.
- Routed live marker detection through timestamped higher-resolution preview images without increasing SLAM/depth input size.
- Added native-attitude flags so tilted/inverted ToF returns are not presented as clearance below.

- Audited separate ToF/height signals across 19 recordings; preserved raw values and unconfirmed units.
- Added raw downward-range, altitude-estimate, visual-Z and wall-marker camera-height displays. Surface changes remain candidates, not landing approval.
- Added a testable scripted-mission sequence preview without flight outputs.

- Added live ArUco IDs 0–5, camera-relative range and pose-quality feedback.
- Save a stable grounded ID 0 camera reference and timestamped marker observations for manual teaching flights.
- Hide stale readings. Keep marker processing passive: no RTH, room boundary enforcement or automatic landing is enabled.
- Wall-sheet bottoms at 4 ft correspond to marker centres at 1.361228 m; ID 0 placement is independent.


## December 11, 2026 — Manual step-and-rescan experiment (local)

- Added live tracking-health feedback and forward-step pauses for stale visual poses, weak landmarks and coordinate resets. Require stable visual recovery and forward release after a tracking stop.
- Selected the benchmarked 196-pixel metric-depth input for Intel live flights; post-flight processing stays unchanged.

- Checked the newest flight: stale movement/person data and the old four-second timeout ended short steps before the distance budget. Increased the bounded timeout to ten seconds while retaining freshness stops.
- Measure horizontal displacement from the step origin so position jitter cannot accumulate as travelled distance.
- Queue dense room reconstruction until the active session ends to prioritize live processing.
- Added an estimated live drone marker for matching capture frames and accepted room alignments. Hide stale, lost or unaligned poses without resetting the view. Exploration remains preview-only.

- Diagnosed the second dining-room test: the 40% battery reserve stopped stepping about 13 seconds after it was enabled. Kept that reserve unchanged.
- Battery/status cutoff and test expiry now latch a clear step-stopped state instead of silently falling back to continuous avoidance. Recovery requires an explicit OFF/ON request after resolving the cause.
- Hover/Stop cancels the current step and rescans without turning the whole test off; Land still disarms it.

- Checked the dining-room test: hover-settling resets, stale person frames and duplicate motion timestamps interrupted steps.
- Set experimental person-detection freshness to one second. People detections still stop forward motion; stale data still blocks it.
- Allowed small hover corrections during experimental settling, while checking position drift and sustained motion.
- Deduplicated motion records and rejected backward timestamps instead of retiming old data.
- Separated strict controls from the experimental button to prevent accidental mode changes.
- Simplified manual avoidance to one ON/OFF button. Shadib gets step mode; other Apple Silicon profiles also get a step/continuous dropdown. Mode changes stop movement and turn avoidance OFF. New sessions start OFF with a visible warning.

- Added an optional manual step mode: check four feet of forward clearance, request one short forward step, brake before the two-foot budget, stop and wait for a new scan.
- Holding forward now repeats completed steps after three seconds of settling and a fresh accepted scan. Faults still require release or OFF/ON.
- Added position-based step accounting, a time limit, and stops for stale tracking, jumps, people and manual intervention.
- Kept current camera depth and hardware motion marked unvalidated. Strict steps remain gated. Added a separate two-minute experimental manual test that explicitly permits estimates, with person/freshness/tracking stops retained. Actual two-foot stopping accuracy is not proven.

## December 5, 2026 — Checkpoint 4

- Added Bluetooth controller support for manual recovery and flight control.
- Added guided controller mapping, an Xbox-style diagram and an input tester.
- Added a hold-to-move button and a deliberate motor-arming gesture.
- Added a command supervisor that gives human input priority.
- Started testing autonomy and obstacle stopping; autonomous exploration is still disabled.
- Added 2D and 3D occupancy views for saved rooms and a live local grid preview.
- Added local NAFNet AI deblurring for optional post-flight frame recovery.
- Improved cross-flight alignment, floor orientation, photo textures and tentative object labels.
- Added higher-detail SLAM processing and tracking statistics for recordings.
- Added tape-measure depth tests. The tests exposed inaccurate distances and slow processing.
- Made live processing lighter and kept heavy room processing for after flights.
- Added clearer messages explaining why forward movement is blocked.
- Updated setup and model downloads for Intel and Apple Silicon laptops.
- Added screenshots of the app, controller setup, room maps and recordings.

Still to fix:

- Depth estimates and map alignment are not reliable enough for safe autonomous flight.
- The three-foot target is not validated collision protection. Unknown or stale range blocks forward input.
- Automatic exploration, takeoff and return to the launch point are not implemented. At 40% battery autonomy stops; return and landing are manual.
- Apple Silicon model runtime and flight need a teammate test; local tests here ran on Intel.

## November 21, 2026 — Checkpoint 3: TelloTubby

- Added the eight-second prototype welcome; click anywhere to dismiss it.
- Added indoor depth and wall/door segmentation, surface meshes, and experimental OctoMap export. Door states and distances still need validation.
- Added **Build room from all recordings** so mapping can run in the background without watching playback. Completed recordings are reused on later builds.
- Added a recording library with search, unassigned previews, room assignment while watching, unlinking, and confirmed permanent deletion.
- Added an offline path-preview tool. It does not control the drone; autonomous navigation is not enabled.
- Named the app TelloTubby. Start it with `python3 app.py`; opening it does not connect to the drone.
- Added Shadib, Nahil, and Rian profiles with hardware-aware settings.
- Added rooms to keep recordings, processing sessions, and saved map captures together.
- Added buttons to play recordings or start and end a recorded flight using the existing dashboard.
- Added a persistent 3D room view. Matching captures can be combined; captures that fail alignment stay separate.
- Checked telemetry unit conventions using recorded tests. Position accuracy, coordinate alignment, and map scale still need work.
- Added an optional experimental position-fusion mode; it stays off by default.
- Tested full recording playback, session shutdown, and saved-map persistence. Real flight through the new app still needs a hardware test.

## October 31, 2026 — current work

- Changed the default Tello connection from our original DIY ROS driver to an adapted community driver based on PedroS235/tello_ros2_driver. The old driver is still available with `--driver legacy`.
- Added more telemetry and flight-log capture, plus image timestamps linked to nearby telemetry samples. Units, axes, and timing still need checking.
- Added a ground/table launch option to record where the flight started.
- Added recording and playback of camera images and real telemetry together, so everyone can develop without flying each time.
- Added an experimental floor-plan mapper using YOLO detections, SLAM landmarks, telemetry, and relative depth when matching data is available.
- Added a visual-map fallback when telemetry cannot be aligned with SLAM. Unaligned telemetry is kept separate rather than mixed into the geometry.
- Tested mapping on recorded flights. It can place some objects, but accuracy, tracking loss, and consistent placement still need work.

## Earlier prototype work

- Connected the Tello camera and telemetry to ROS 2.
- Added manual flight controls, speed modes, and a browser dashboard.
- Built Stella VSLAM and connected it to the camera stream for pose estimates and sparse landmarks.
- Added Rian's V4 vision system to the dashboard.
- Switched the fast object-detection worker to a smaller YOLO nano segmentation model.
- Worked on slowdown by separating YOLO and relative-depth processing and prioritizing fresh images for detection. Relative depth is still slow.
- Added sharper camera previews while keeping smaller images for SLAM processing.
- Added a single startup command and laptop-aware setup/update scripts for the group.

These notes describe the prototype changes, not a claim that every feature is accurate or tested on every laptop.
