"""Command line:

    uv run python -m ball_tracker probe                 # which resolutions / fps the webcam really gives
    uv run python -m ball_tracker calibrate --mat-width 0.62 --mat-length 1.83 --camera-height 1.05
    uv run python -m ball_tracker run --show            # track and send putts to Unity
"""

from __future__ import annotations

import argparse

from . import app
from .calibration import Calibration, click_points
from .camera import Camera, probe
from .settings import CALIBRATION_FILE, CameraSettings, DetectorSettings, LinkSettings, ShotSettings


def camera_args(p: argparse.ArgumentParser) -> None:
    d = CameraSettings()
    p.add_argument("--camera", type=int, default=d.index, help="camera number (0 = first)")
    p.add_argument("--width", type=int, default=d.width)
    p.add_argument("--height", type=int, default=d.height)
    p.add_argument("--fps", type=int, default=d.fps)
    p.add_argument("--exposure", type=float, default=None,
                   help="manual exposure, log2 seconds (-6 = 1/64 s, -7 = 1/128 s). Shorter = less motion blur")
    p.add_argument("--backend", choices=["msmf", "dshow", "any"], default=d.backend)


def camera_settings(a) -> CameraSettings:
    return CameraSettings(index=a.camera, width=a.width, height=a.height, fps=a.fps, exposure=a.exposure,
                          backend=a.backend)


def main() -> None:
    parser = argparse.ArgumentParser(prog="ball_tracker", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("probe", help="print the camera's real resolutions and frame rates")
    p.add_argument("--camera", type=int, default=0)
    p.add_argument("--backend", choices=["msmf", "dshow", "any"], default=CameraSettings().backend)

    c = sub.add_parser("calibrate", help="click 4 points of a known rectangle on the mat")
    camera_args(c)
    c.add_argument("--mat-width", type=float, default=0.62, help="rectangle width across (m)")
    c.add_argument("--mat-length", type=float, default=1.83, help="rectangle length along the putt (m)")
    c.add_argument("--camera-height", type=float, default=0.0,
                   help="lens height above the mat (m); corrects the ball centre height. 0 = off")

    r = sub.add_parser("run", help="track putts and send them to Unity")
    camera_args(r)
    r.add_argument("--detector", choices=["blob", "yolo"], default="blob")
    r.add_argument("--threshold", type=int, default=0, help="brightness for 'white' 0..255 (0 = automatic)")
    r.add_argument("--show", action="store_true", help="show a window with the camera and detections")
    r.add_argument("--exit-without-unity", action="store_true",
                   help="quit when Unity stops sending heartbeats (used when Unity starts the tracker)")

    a = parser.parse_args()
    if a.command == "probe":
        probe(a.camera, a.backend)
    elif a.command == "calibrate":
        calibrate(a)
    else:
        app.run(camera_settings(a), DetectorSettings(threshold=a.threshold), ShotSettings(), LinkSettings(),
                a.detector, a.show, a.exit_without_unity)


def calibrate(a) -> None:
    camera = Camera(camera_settings(a))
    try:
        print("Click the 4 corners of the rectangle in this order: near-left, near-right, far-right, far-left.\n"
              "(near = where the ball starts, far = towards the target). Enter = save.")
        points = click_points(camera)
    finally:
        camera.close()
    if points is None:
        print("Cancelled.")
        return
    cal = Calibration(image_size=camera.size, image_points=points, width=a.mat_width, length=a.mat_length,
                      camera_height=a.camera_height)
    cal.save(CALIBRATION_FILE)
    print(f"Saved {CALIBRATION_FILE} ({a.mat_width} x {a.mat_length} m, image {camera.size[0]}x{camera.size[1]}).")


if __name__ == "__main__":
    main()
