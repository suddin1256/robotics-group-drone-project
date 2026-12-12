# Marker teaching flight

Restart `python3 app.py` and start a new live session with vision enabled.
The dashboard has a **Marker positioning - manual teaching** panel. No marker
worker sends commands; RTH and automatic landing are not implemented here.

Before takeoff, point the grounded drone at ID 0 and hold still. Five distinct
stable frames with a sufficiently large marker and a fresh grounded status save
the camera-to-marker reference. This is a reference for the launch setup, not
a surveyed landing target or proof that the box is underneath the drone.
If ID 0 is absent or not visible, no home reference is invented.

Fly manually, pause while looking at each wall marker, and turn slowly enough
to preserve visual tracking between views. Markers need not be centred on walls.
The wall print mounting specification uses the bottom of the untrimmed US Letter
sheet at 4 ft, placing the marker centre at 1.361228 m above the floor. ID 0 has
an independent placement and height. All black squares are 150 mm.

Known marker size supplies metric camera-relative observations. Learning a shared
room frame still needs connected observations: co-visible tags, or tracked visual
motion between tag views. Disconnected observations cannot establish their relative
positions merely from their IDs. A wall marker is a reference, not a surveyed wall
extent or evidence of obstacle clearance.

The panel shows range, perpendicular distance to the marker plane and pose quality.
At less than 24 pixels per marker edge, detections remain coarse references and are
not marked usable for precise pose testing. Stable means five fresh frames with
small position changes; it does not mean navigation accuracy has been validated.
Missing/stale frames hide the preview and remove current position readings.

Per-frame observations are archived in the session's `runtime/live/marker-frames/`
with original camera timestamps, IDs, corners and marker-to-camera transforms.
They can be associated with exact-frame SLAM and telemetry in postprocessing.
`marker-home-reference.json` stores the initial grounded ID 0 camera reference;
`marker-status.json` is the current passive status. Starting a new session clears
old runtime marker state. Playback is passive too.

For the first teaching flight, return and land manually. A future return controller
must verify position, approach clearance and landing-zone alignment separately.
One foot from ID 0 alone cannot establish the centre or height of a box.

## Marker-assisted mapping and return preview

Room rebuilding now pairs marker observations with matching SLAM frames to check
metric scale, orient the map using upright wall tags and apply the stated wall
mounting height. Conflicting or disconnected observations stay separate. A merge
based on markers alone needs two shared, spatially separated tags. Missing surfaces
remain unknown; marker constraints do not fill holes or validate navigation.

The earlier 12:34 bedroom capture was rebuilt with connected IDs 0, 3 and 4. IDs 1 and 2
do not yet have sufficient connected evidence. Refresh its 3D room view to see
the marker anchors; another full recording reprocess is unnecessary for this result.

The live marker panel also has a read-only return-direction preview. ID 0 need
not be visible from the launch box: the worker keeps the grounded camera view
in memory for the current run and tries to reconnect it to visual landmarks.
It requires a checked scale, a connected launch reference and fresh tracking.
Tracking loss requires the launch reference to be checked again; a map reset
invalidates the old reference. The displayed distance includes vertical separation
from the grounded camera and is not a flight-height or obstacle-clearance command.

Next, restart the app and make a short manual out-and-back with vision enabled.
Hold the grounded camera steady first, then fly slowly while keeping textured
features and markers in view. Check whether the preview becomes available and
whether its direction/distance change sensibly on the way back. Return and land
manually. The saved bedroom replay did not establish a usable return reference
through its tracking losses, so automatic RTH and landing remain disabled.

## Read-only marker recovery

The return preview can now fall back to stationary markers while visual tracking
is unavailable. It learns frozen anchors only while the current-session visual
launch connection and marker-derived scale pass their checks. Each anchor needs
at least 12 observations over one second with held-out position/orientation checks.
Recovery needs three fresh consistent poses; small tags, pose disagreements,
missing views, map resets and a new grounded setup remove the estimate. This
does not restart SLAM or authorize movement, obstacle clearance or landing.

The newest bedroom replay learned IDs 0, 1 and 2 and produced 544 recovery
observations during the final SLAM loss, about 298.5–377.2 seconds. The replay
uses launch-check events actually recorded earlier by the live worker, not a
new independent verification of launch recognition. Marker positions and home
accuracy remain unmeasured; this is not an automatic-return flight test.

## Higher-resolution marker input

The marker worker now consumes the timestamped 640x480 compressed preview when available. Capture time and original source time are stored with the JPEG in one atomic packet; old frames cannot be refreshed by rereading the file. Older sources with no preview use the original 320x240 packet. SLAM and depth inputs are unchanged. Recorded preview data can be re-detected offline with scripts/reprocess_marker_preview.py after extraction with audit_home_marker.py --preview.
