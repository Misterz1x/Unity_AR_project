"""Camera image <-> mat (floor) coordinates.

Click 4 points of a known rectangle on the mat (the mat corners, or tape marks):
  1 near-left, 2 near-right, 3 far-right, 4 far-left
"near" = the end where the ball starts, "far" = towards the target, left / right looking at the target.
Mat coordinates (m): x = right, y = towards the target, origin at point 1.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

from .settings import BALL_DIAMETER

POINT_NAMES = ["1 near-left", "2 near-right", "3 far-right", "4 far-left"]


@dataclass
class Calibration:
    image_size: tuple[int, int]  # (width, height) the points were clicked in
    image_points: list[tuple[float, float]]  # 4 clicked pixels
    width: float  # rectangle size across (m)
    length: float  # rectangle size along the putt (m)
    camera_height: float = 0.0  # lens above the mat (m); > 0 corrects for the ball centre being above the mat

    @property
    def mat_points(self) -> np.ndarray:
        w, l = self.width, self.length
        return np.array([[0, 0], [w, 0], [w, l], [0, l]], dtype=np.float32)

    def homography(self) -> np.ndarray:
        """Image pixels -> mat metres."""
        return cv2.getPerspectiveTransform(np.asarray(self.image_points, np.float32), self.mat_points)

    def to_mat(self, pixels) -> np.ndarray:
        """Image pixels (N, 2) -> mat metres (N, 2), corrected for the ball centre height."""
        pts = np.asarray(pixels, np.float32).reshape(-1, 1, 2)
        mat = cv2.perspectiveTransform(pts, self.homography()).reshape(-1, 2)
        return self.correct_height(mat)

    def correct_height(self, mat_points: np.ndarray) -> np.ndarray:
        """The camera sees the ball centre (21 mm up), which lands too far from the camera on the mat.
        Pull it back towards the point under the camera (taken as the image centre)."""
        if self.camera_height <= BALL_DIAMETER:
            return mat_points
        centre = cv2.perspectiveTransform(
            np.array([[[self.image_size[0] / 2, self.image_size[1] / 2]]], np.float32), self.homography()
        ).reshape(2)
        k = (self.camera_height - BALL_DIAMETER / 2) / self.camera_height
        return centre + (mat_points - centre) * k

    def ball_to_image(self, mat_points) -> np.ndarray:
        """Where a ball at these (height-corrected) mat points appears in the image: undoes correct_height."""
        pts = np.asarray(mat_points, np.float64).reshape(-1, 2)
        if self.camera_height > BALL_DIAMETER:
            centre = cv2.perspectiveTransform(
                np.array([[[self.image_size[0] / 2, self.image_size[1] / 2]]], np.float32), self.homography()
            ).reshape(2)
            k = (self.camera_height - BALL_DIAMETER / 2) / self.camera_height
            pts = centre + (pts - centre) / k
        return self.to_image(pts)

    def to_image(self, mat_points) -> np.ndarray:
        pts = np.asarray(mat_points, np.float32).reshape(-1, 1, 2)
        return cv2.perspectiveTransform(pts, np.linalg.inv(self.homography())).reshape(-1, 2)

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), indent=2))

    @staticmethod
    def load(path: Path) -> "Calibration":
        d = json.loads(path.read_text())
        return Calibration(
            image_size=tuple(d["image_size"]),
            image_points=[tuple(p) for p in d["image_points"]],
            width=d["width"],
            length=d["length"],
            camera_height=d.get("camera_height", 0.0),
        )


def click_points(camera, window: str = "Calibration") -> list[tuple[float, float]] | None:
    """Live view; click the 4 points in order. Backspace = undo, Enter = done, Esc = cancel."""
    points: list[tuple[float, float]] = []

    def on_mouse(event, x, y, _flags, _param):
        if event == cv2.EVENT_LBUTTONDOWN and len(points) < 4:
            points.append((float(x), float(y)))

    cv2.namedWindow(window, cv2.WINDOW_NORMAL)
    cv2.setMouseCallback(window, on_mouse)
    try:
        while True:
            frame = camera.latest()
            if frame is None:
                if cv2.waitKey(10) == 27:
                    return None
                continue
            view = frame.copy()
            for i, p in enumerate(points):
                cv2.circle(view, (int(p[0]), int(p[1])), 6, (0, 255, 0), 2)
                cv2.putText(view, POINT_NAMES[i], (int(p[0]) + 8, int(p[1]) - 8),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            if len(points) >= 2:
                cv2.polylines(view, [np.int32(points)], len(points) == 4, (0, 255, 0), 1)
            hint = (f"Click {POINT_NAMES[len(points)]}" if len(points) < 4 else "Enter = save") + \
                   "   Backspace = undo   Esc = cancel"
            cv2.putText(view, hint, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 4)
            cv2.putText(view, hint, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            cv2.imshow(window, view)
            key = cv2.waitKey(10)
            if key == 27:
                return None
            if key == 8 and points:
                points.pop()
            if key in (13, 10) and len(points) == 4:
                return points
    finally:
        cv2.destroyWindow(window)
