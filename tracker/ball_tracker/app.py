"""Main loop: camera -> detector -> shot tracker -> Unity."""

from __future__ import annotations

import time

import cv2
import numpy as np

from .calibration import Calibration
from .camera import Camera
from .detector import make_detector
from .link import UnityLink
from .settings import CALIBRATION_FILE, CameraSettings, DetectorSettings, LinkSettings, ShotSettings
from .shot import Launch, ShotTracker, State

GREEN, YELLOW, RED, WHITE, CYAN = (0, 220, 0), (0, 220, 255), (0, 0, 255), (255, 255, 255), (255, 220, 0)


def run(cam_s: CameraSettings, det_s: DetectorSettings, shot_s: ShotSettings, link_s: LinkSettings,
        detector_kind: str, show: bool, exit_without_unity: bool) -> None:
    if not CALIBRATION_FILE.exists():
        raise SystemExit("No calibration yet. Run: uv run python -m ball_tracker calibrate")
    cal = Calibration.load(CALIBRATION_FILE)

    camera = Camera(cam_s)
    if camera.size != tuple(cal.image_size):
        camera.close()
        raise SystemExit(f"Camera gives {camera.size[0]}x{camera.size[1]} but the calibration was made at "
                         f"{cal.image_size[0]}x{cal.image_size[1]}. Use the same --width/--height or calibrate again.")
    detector = make_detector(detector_kind, cal, det_s)
    tracker = ShotTracker(shot_s)
    link = UnityLink(link_s)
    print(f"Tracking with {detector_kind} at {camera.size[0]}x{camera.size[1]}. "
          f"Shots -> udp://{link_s.host}:{link_s.port}. Ctrl+C or Esc (in the window) to stop.")

    fps, last_t, last_status = 0.0, None, 0.0
    last_launch: Launch | None = None
    try:
        while True:
            item = camera.next()
            if item is None:
                link.send({"type": "status", "state": "no_camera", "fps": 0.0, "message": "No frames from the camera."})
                continue
            t, frame = item
            if last_t is not None and t > last_t:
                fps = 0.9 * fps + 0.1 / (t - last_t) if fps else 1.0 / (t - last_t)
            last_t = t

            candidates = detector.detect(frame)
            launch = tracker.update(t, [c.mat for c in candidates])
            if launch is not None:
                last_launch = launch
                link.send({"type": "shot", "speed": round(launch.speed, 4), "angle": round(launch.angle_deg, 3),
                           "points": launch.points, "deceleration": round(launch.deceleration, 3),
                           "time": round(launch.timestamp, 4)})
                print(f"Putt: {launch.speed:.2f} m/s, {launch.angle_deg:+.1f} deg, {launch.points} points, "
                      f"mat deceleration {launch.deceleration:.2f} m/s^2")

            now = time.perf_counter()
            if now - last_status > 0.2:
                last_status = now
                link.send({"type": "status", "state": tracker.state.value, "fps": round(fps, 1),
                           "message": tracker.message})
                if exit_without_unity and not link.unity_alive():
                    print("Unity stopped sending heartbeats; exiting.")
                    break

            view = draw(frame, cal, candidates, tracker, last_launch, fps, detector.last_threshold)
            link.send_preview(view)
            if show:
                cv2.imshow("Ball tracker", view)
                if cv2.waitKey(1) == 27:
                    break
    except KeyboardInterrupt:
        pass
    finally:
        link.send({"type": "status", "state": "stopped", "fps": 0.0, "message": "Tracker stopped."})
        camera.close()
        link.close()
        cv2.destroyAllWindows()


def draw(frame, cal: Calibration, candidates, tracker: ShotTracker, launch: Launch | None, fps: float,
         threshold: int) -> np.ndarray:
    view = frame.copy()
    corners = cal.to_image(cal.mat_points)
    cv2.polylines(view, [np.int32(corners)], True, CYAN, 2)
    # Target direction: an arrow along the mat axis from the near edge.
    a = cal.to_image([[cal.width / 2, 0.05], [cal.width / 2, min(0.4, cal.length)]])
    cv2.arrowedLine(view, tuple(np.int32(a[0])), tuple(np.int32(a[1])), CYAN, 2, tipLength=0.15)

    for c in candidates:
        px = (int(c.pixel[0]), int(c.pixel[1]))
        cv2.circle(view, px, 14, YELLOW, 2)
        # Position on the mat (cm): x = across from the left edge, y = along from the near edge. To check the calibration.
        label = f"x {c.mat[0] * 100:.1f}  y {c.mat[1] * 100:.1f} cm"
        cv2.putText(view, label, (px[0] + 18, px[1] - 18), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 4)
        cv2.putText(view, label, (px[0] + 18, px[1] - 18), cv2.FONT_HERSHEY_SIMPLEX, 0.6, YELLOW, 2)
    if tracker.rest is not None:
        r = cal.ball_to_image([tracker.rest])[0]
        cv2.circle(view, (int(r[0]), int(r[1])), 20, GREEN, 2)
    trail = tracker.trail
    if len(trail) >= 2:
        cv2.polylines(view, [np.int32(cal.ball_to_image(trail))], False, RED, 2)

    lines = [f"{tracker.state.value.upper()}   {fps:4.1f} fps" + (f"   thr {threshold}" if threshold else "")]
    if launch is not None:
        lines.append(f"Last putt: {launch.speed:.2f} m/s  {launch.angle_deg:+.1f} deg  ({launch.points} pts)")
    if tracker.message:
        lines.append(tracker.message)
    for i, text in enumerate(lines):
        y = 32 + i * 30
        cv2.putText(view, text, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 4)
        cv2.putText(view, text, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                    GREEN if tracker.state == State.READY else WHITE, 2)
    return view
