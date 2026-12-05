# Update log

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
