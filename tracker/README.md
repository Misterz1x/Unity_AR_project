# Ball tracker

Fixed webcam above a dark mat. Tracks the real white ball over its first part of the roll, measures
launch speed and direction, and sends them to Unity (FamousGreens scene, "Switch to AR (camera)").

## Setup (once)
```
cd tracker
uv sync                 # OpenCV + numpy
uv sync --extra yolo    # optional: YOLO ball model (models/golf_ball_yolo26x_v2.pt), torch with CUDA
```

## Camera and mat
- Camera about elbow height (~1 m), looking down at the mat, still (tripod / clamp). Long side of the
  picture along the putt. It should see the ball's start spot and the first 60–80 cm of the roll.
- Bright, even light: less motion blur. Something behind the measured zone to stop the real ball.
- `uv run python -m ball_tracker probe` shows the real fps per resolution.
  Sandberg 1080 HD: 30 fps with the default backend (msmf), only 25 fps with dshow.

## Calibrate (after every camera move)
```
uv run python -m ball_tracker calibrate --mat-width 0.62 --mat-length 1.83 --camera-height 1.05
```
Click 4 corners of a known rectangle: near-left, near-right, far-right, far-left
(near = ball start, far = towards the target). If the whole mat is not in view, put tape marks on
both long edges at a known distance and give that as `--mat-length`. `--camera-height` = lens above the
mat in metres (corrects for the ball centre being 21 mm above the mat). Saved to `calibration.json` (not committed).

## Run
Unity starts the tracker itself when you press "Switch to AR (camera)" (needs `uv` on the PATH).
To start it by hand, with a window showing the detections:
```
uv run python -m ball_tracker run --show
```
Options: `--detector yolo`, `--threshold 150` (fixed brightness for "white"), `--width/--height`
(must match the calibration), `--exposure -7` (if the webcam supports manual exposure).

States: SEARCHING (no ball at rest) -> READY (ball still for 8 frames) -> ROLLING (measuring) -> COOLDOWN.

## What is sent (UDP, localhost)
| Port | Direction | Content |
|---|---|---|
| 5005 | -> Unity | JSON `{"type":"shot","speed":1.82,"angle":-0.6,"points":9,"deceleration":0.7,"time":...}` and `{"type":"status",...}` |
| 5006 | -> Unity | JPEG camera preview with mat and ball drawn in |
| 5007 | <- Unity | heartbeat; with `--exit-without-unity` the tracker quits 3 s after Unity stops |

`angle` = degrees off the mat's long axis, + = right. In Unity the mat axis is the aim arrow.

## Method
Ball: white blob in a top-down view of the mat (1 px = 1 mm). Direction: line through the rest spot and
all positions. Speed: distance along that line fitted as `s = s0 + v t - d t^2 / 2` (d = mat friction),
taken back to the rest spot = speed at impact. Tests: `uv run python -m pytest`.
