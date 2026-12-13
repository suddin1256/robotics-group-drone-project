# TelloTubby

Our robotics class project uses a Ryze Tello to record flights and build room maps. TelloTubby is our local web app for controller setup, recordings, object detection, 3D room views and occupancy grids. It uses ROS 2, Stella VSLAM, YOLO and depth models.

The connections and manual flight work. Mapping is still a work in progress: positions and distances are not yet reliable. A command supervisor and forward stopping checks are available, but physical clearance and autonomous flight are not validated.

## Checkpoint 4 updates

- Split the flight dashboard into Manual Control, Vision, Maps and Telemetry tabs.
- Added printed markers to help with room mapping and positioning when VSLAM loses tracking.
- Added a return-direction preview and tested marker recovery using recorded flights.
- Continued testing autonomy. Full room scanning, return home and automatic landing are still not reliable enough to enable.
- Added Bluetooth controller support for manual recovery and flight control.
- Added marker-assisted room mapping and a read-only return-direction preview. See [marker testing](docs/marker-teaching.md).
- Added a controller diagram, input tester and guided button mapping for PocketPad, Xbox and PlayStation layouts.
- Added a supervisor so human control takes priority over autonomy inputs.
- Started testing autonomy, obstacle stopping and scan planning. Automatic exploration is still disabled.
- Added a 2D and 3D occupancy-map tab for each room.
- Added local AI deblurring to try recovering blurry frames after a flight.
- Improved room alignment, floor orientation, object labels and photo-textured 3D views.
- Added higher-detail recorded processing and more SLAM tracking information.
- Added measured-distance tests and found that depth estimates still need work.
- Reduced the number of models running during live flights. Heavier processing runs afterward.
- Updated setup and dependency downloads for the group's Intel and Apple Silicon Macs.

## Why autonomy is still limited

Our autonomy tests have not yet achieved reliable automatic room scanning or return and landing. The Tello has one forward camera, downward positioning sensors and a Wi-Fi connection. It does not have a depth camera or sensors covering every direction. A single camera has difficulty judging distance on plain walls, in poor light and when the video becomes blurry or damaged.

The older Intel Mac also takes time to run the vision models. In the latest bedroom flight, depth results were typically about 1.3 seconds old, and VSLAM lost tracking during parts of the flight. The recorded video also contained visible block artifacts. These delays and tracking gaps make stopping and returning to a precise landing spot difficult. We have not proved that Wi-Fi or laptop speed alone caused every failure.

Printed markers are development references that help the system estimate position and reconnect observations. In a recorded test, marker recovery produced position estimates during a VSLAM tracking loss. This is progress, but it does not prove that the drone can safely fly back or land by itself. Automatic exploration, return home and landing remain disabled; testing uses manual control and read-only previews.

Apple Silicon setup uses native ARM dependencies. The new marker and dashboard features do not require CUDA or a paid AI service. GitHub's Apple Silicon runner passed vision dependency installation, package consistency checks, model imports, a small deblur network check and the Python tests. A full setup and live-flight test on a group member's Mac are still needed. The pinned ONNX Runtime package requires macOS 14 or newer on Apple Silicon.

Printable references: [home marker ID 0](output/pdf/tellotubby-home-marker-id-0-letter.pdf) and [wall markers IDs 1–5](output/pdf/tellotubby-wall-markers-ids-1-to-5-letter.pdf). Print at actual size and check the 150 mm black square. See [marker setup and limits](docs/marker-teaching.md).

## Screenshots

Experimental 3D room reconstruction. Labels and geometry can still be wrong.

![Photo-textured room reconstruction with tentative object labels](docs/images/checkpoint-4/room-reconstruction.png)

Saved occupancy at an adjustable height. Orange is occupied evidence, blue is free-space evidence, gray is uncertain and unseen space stays unknown.

![Two-dimensional occupancy map and height controls](docs/images/checkpoint-4/occupancy-map.png)

<details>
<summary>Profiles, recordings and controller setup</summary>

Choose a local laptop profile.

![Shadib, Nahil and Rian laptop profiles](docs/images/checkpoint-4/profiles.png)

Keep recordings linked to their room and process them later.

![Saved flights and room processing history](docs/images/checkpoint-4/recordings.png)

Test and map controller inputs without connecting the drone.

![Controller mapping and input tester](docs/images/checkpoint-4/controller-setup.png)

</details>

## First-time setup

Install Git and Python 3 first. On Windows, use Ubuntu inside WSL2. See [laptop setup notes](docs/team-setup.md) for platform details.

Run these while connected to the internet, before switching to the Tello Wi-Fi:

```bash
git clone https://github.com/suddin1256/robotics-group-drone-project.git
cd robotics-group-drone-project
python3 bootstrap.py --hardware --vision --slam --deblur
```

Setup detects the supported platform and downloads the dependencies and models. The SLAM build can take a while; fresh builds on other laptops still need testing. If it fails, use `--no-slam` for camera and vision testing until the build is fixed.

For later updates, stop the program and run:

```bash
python3 update.py
```

This follows the GitHub default checkpoint branch, installs changed dependencies and prepares the vision, mapping and local deblur models. It stops if you have local edits or unshared commits. Stay on normal internet Wi-Fi until setup finishes. Downloads and the SLAM build can take a while.

If your clone is still on Checkpoint 3, switch once before using the new updater:

```bash
git fetch origin
git switch --track origin/checkpoint-4
python3 update.py
```

If `checkpoint-4` already exists locally, use `git switch checkpoint-4` instead. Keep local edits committed or stashed first. Installed environments, recordings and model weights are not stored in Git.

## Commands

### Open TelloTubby

```bash
python3 app.py
```

The browser opens at http://127.0.0.1:8000. Nothing connects to the drone until you start a flight.

The flight dashboard has one **Object avoidance ON/OFF** button. Shadib's profile uses step-and-rescan; other Apple Silicon profiles also have a Step/Continuous dropdown. New sessions start OFF, without person or obstacle stops. After manual takeoff, turn ON with neutral controls to start an experimental step test using unvalidated estimates. Continuous mode still requires validated distances and may block movement. Human input cancels autonomy. See [the supervisor and its limits](docs/command-supervisor.md).

With the indoor metric mapping models prepared, the dashboard also shows estimated distances, a rolling local occupancy map and scan viewpoint previews. Its distance test collects ten frames against a distance you measure with a tape measure. Unknown space stays blocked. These previews cannot move the drone and are not yet a shared room navigation map.

1. Choose Shadib, Nahil, Rian, or enter your name. Profiles detect the laptop hardware. Prepared mapping models use indoor metric depth; older MiDaS and Nahil's ONNX depth mode remain available as alternatives.
2. Create a room or open an existing room.
3. Use **Add existing recording** to link a flight from `Documents/tello-recordings`, then **View & process** to open the current dashboard with SLAM and vision.
4. For a new flight, choose **New recorded flight**, follow the Tello Wi-Fi instructions, and start. Land before ending the session. Its recording will appear in that room.
5. Open **3D room view** to see the saved reconstruction and individual map captures.
6. Open **Occupancy map** for 3D cells or a 2D height slice. Rebuild the room after adding flights, then refresh the saved occupancy.
7. Use **Controller setup** in the sidebar to test or map a controller before flying.

Rooms, recordings, and processing history stay in `.local/room_app`. Existing recordings stay in their original folders. These files are local and are not uploaded to GitHub. Back up the room folder and any linked recordings together.

Room reconstruction is experimental: matching map captures can be combined, while captures that do not match stay separate. This does not yet produce a reliable metric room model or safe flight paths. The commands below remain available for development.

**New surface mapper:** Use **Prepare mapping models** in the library while online to enable indoor metric depth and wall/door segmentation. Reprocess a recording, then choose **Textured surfaces** or **Wall / floor / door labels** in its 3D room view. Door states are tentative; this does not enable autonomous flight. See [surface mapping and test results](docs/dense-room-mapping.md).

**Build without playback:** In a room's **3D room view**, click **Build room from all recordings**. It processes the saved flights in the background, estimates camera poses, runs the vision models on keyframes, and links overlapping captures into a shared room map. Progress and a stop button are in the same tab. Click again after adding recordings; completed work is reused. Keep the app running while it builds.

**Sort recordings:** Open **All recordings** in the sidebar. Search or filter to **Unassigned only**, then use **Preview** to watch a flight without running the mapping models. Choose or create its room above the video and save the assignment while watching. **Manage → Unlink from room** keeps the files and saved processing results. **Delete recording permanently** removes the original folder and its processing results after you type its name; stop its playback first. **Scan for recordings** finds new bags in `Documents/tello-recordings`, including incomplete captures.

Run commands from the project folder. Open **[the dashboard](http://127.0.0.1:8082)** manually after starting.

Update from Nahil (11-03-2026):
Add `--depth-model depth-anything` to any `--vision` command for faster relative depth (Depth Anything V2 Small through ONNX Runtime instead of MiDaS; not on Intel Macs). See [performance modes](docs/performance.md#optional-depth-anything-depth-model).

To start with this model:
```bash
python3 start.py --driver community --vision --depth-model depth-anything
```

Fly and Record:
```bash
python3 start.py --driver community --vision --depth-model depth-anything --enable-flight --record
```

### Play a recorded flight with all systems

```bash
python3 start.py --bag /path/to/recording_folder --slam-all-frames --vision
```

Use the whole ROS bag folder, not just its `.mcap` file. Playback uses real recorded video and telemetry and cannot fly the drone. Recordings are stored separately from GitHub; each teammate needs a local copy.

On Shadib's Mac, using the existing environments and test recording:

```bash
cd ~/Documents/robotics-group-drone-project
python3 start.py --reuse-existing \
  --bag ~/Documents/tello-recordings/flight_20261031_130708 \
  --slam-all-frames --vision
```

Add `--rate 0.5` for half-speed playback. `--slam-all-frames` lets SLAM process every recorded image in order; the vision models process selected fresh frames independently.

### Connect to the drone without enabling flight

Turn on the Tello, connect the laptop to its TELLO Wi-Fi, and close other apps connected to the drone.

```bash
python3 start.py --driver community --vision
```

This starts the camera, telemetry, SLAM, vision models, map, and dashboard. Motor arming is disabled.

### Fly with all systems and record the flight

```bash
python3 start.py --driver community --vision --enable-flight --record
```

On Shadib's existing Mac setup:

```bash
cd ~/Documents/robotics-group-drone-project
python3 start.py --reuse-existing --driver community --vision --enable-flight --record
```

Recordings save to `~/Documents/tello-recordings/flight_<date_time>`. Leave off `--record` if you do not want to save a session.

Enable controls in the dashboard, then use:

| Key | Control |
| --- | --- |
| T | Request motor arming |
| W / S | Up / down; hold W to lift after arming |
| A / D | Yaw left / right |
| Up / Down arrows | Forward / backward |
| Left / Right arrows | Slide left / right |
| Space | Request neutral movement / manual takeover |
| L | Request landing |

Slow, Normal, and Fast modes are selected in the dashboard. The launch-surface selector records ground/table information; it does not enforce a height limit. At 40% battery the dashboard turns red; at 20% descent assistance activates. The drone's firmware may also impose landing.

Land before pressing Ctrl+C. There is no automatic ceiling limit, and commands or landing cannot be guaranteed after a connection loss.

### Quick test without a drone or recording

```bash
python3 start.py --demo --no-slam --vision
```

This uses synthetic images and telemetry to check the dashboard and connections, not mapping accuracy.

## What changed

- Rian added two vision models: YOLO for object detection and segmentation, and MiDaS for relative depth.
- Nahil added the faster ONNX Depth Anything option for supported Apple Silicon setups.
- Worked on processing speed for Rian’s vision system by using a smaller YOLO model and running detection and depth separately.
- Changed the original DIY driver to an adapted community Tello driver to access more telemetry and tools.
- Added video and telemetry recording so the group can test using the same flights.
- Connected Stella VSLAM to estimate the camera path and build a landmark map.
- Added a simple experimental floor-plan map using available detections, landmarks, telemetry, and relative depth.
- Added setup and update scripts for the group’s laptops.

See [UPDATE_LOG.md](UPDATE_LOG.md) for more details.

## Issues / next to fix

- Live depth is still too slow and inaccurate for dependable obstacle avoidance on the tested Intel setup. A three-foot setting is a target, not a proven safety boundary.
- With avoidance active, unvalidated or stale perception blocks forward input. Manual-only pause bypasses those checks; it does not make flight safe. Sideways, backward and vertical movement are not protected.
- Automatic exploration, takeoff-height selection and return-to-launch are not implemented. At 40% battery autonomous input is stopped; the operator must return and land.
- Relative depth is not a measured distance. Our metric model also overestimated the 1–5-foot references.
- SLAM can lose tracking, and the floor-plan objects are not consistently accurate.
- Telemetry unit conventions were checked for prototype use; drift, coordinate alignment and timing still limit accuracy.
- Telemetry and SLAM do not always agree. The map uses a visual fallback when they cannot be aligned.
- We need more short, well-lit flight recordings with measured reference distances.
- Apple Silicon package availability and code paths are checked; full model performance and real flight still need teammate verification. The current ONNX package needs macOS 14 or newer. No identical frame-rate promise across laptops.

## Where things are

- `ros/`: drone drivers, ROS nodes, recording playback, and dashboard.
- `vision/`: YOLO, relative depth, and floor-plan mapping.
- `slam/`: Stella VSLAM setup and our adapter.
- `docs/`: extra setup and testing notes.
- `logs/`: output from each running program, useful when something fails.

Keep recordings, downloaded models, and installed environments out of Git. Shadib's `--reuse-existing` option still depends on the old `tello-ros2` and `tello-slam` folders, so do not delete those yet.

Offline model comparison: see [the local replay benchmark](docs/autonomy-benchmark.md) for Intel/Apple Silicon timing tests and reports.
