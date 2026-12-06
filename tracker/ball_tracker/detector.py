"""Finds the ball on the mat in one camera frame.

blob: white blob on the dark mat in a top-down view of the mat. Fast and precise; default.
yolo: the trained YOLO ball model (models/golf_ball_yolo26x_v2.pt) on the camera frame; needs `uv sync --extra yolo`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

from .calibration import Calibration
from .settings import BALL_DIAMETER, BALL_MODEL, DetectorSettings


@dataclass
class Candidate:
    mat: tuple[float, float]  # metres on the mat (height-corrected)
    pixel: tuple[float, float]  # camera image, for drawing


class BlobDetector:
    def __init__(self, cal: Calibration, settings: DetectorSettings):
        self.cal = cal
        self.s = settings
        k = settings.px_per_m
        # Mat metres -> top-down pixels; the target end at the top of the image.
        scale = np.array([[k, 0, 0], [0, -k, cal.length * k], [0, 0, 1]], dtype=np.float64)
        self.to_topdown = scale @ cal.homography()
        self.from_topdown = np.linalg.inv(self.to_topdown)
        self.size = (int(round(cal.width * k)), int(round(cal.length * k)))
        m = int(round(settings.edge_margin * k))
        self.mask = np.zeros((self.size[1], self.size[0]), np.uint8)
        self.mask[m:self.size[1] - m, m:self.size[0] - m] = 255
        self.ball_px = BALL_DIAMETER * k
        self.last_threshold = 0
        self.last_view: np.ndarray | None = None  # top-down image, for debugging

    def detect(self, frame: np.ndarray) -> list[Candidate]:
        top = cv2.warpPerspective(frame, self.to_topdown, self.size, flags=cv2.INTER_LINEAR)
        self.last_view = top
        gray = cv2.cvtColor(top, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (5, 5), 0)
        if self.s.threshold > 0:
            thr = self.s.threshold
        else:
            otsu, _ = cv2.threshold(gray[self.mask > 0], 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            thr = max(int(otsu), self.s.min_brightness)
        self.last_threshold = thr
        _, binary = cv2.threshold(gray, thr, 255, cv2.THRESH_BINARY)
        binary = cv2.bitwise_and(binary, self.mask)
        binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

        contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        found = []
        d = self.ball_px
        for c in contours:
            area = cv2.contourArea(c)
            if area < (0.5 * d * self.s.min_diameter_factor) ** 2 * math.pi:
                continue
            (_, _), (w, h), _ = cv2.minAreaRect(c)
            short, long = min(w, h), max(w, h)
            if short < d * self.s.min_diameter_factor or short > d * 1.6 or long > d * self.s.max_diameter_factor:
                continue
            if area / (math.pi / 4 * w * h + 1e-6) < self.s.min_fill:
                continue
            mo = cv2.moments(c)
            if mo["m00"] <= 0:
                continue
            cx, cy = mo["m10"] / mo["m00"], mo["m01"] / mo["m00"]
            x = cx / self.s.px_per_m
            y = self.cal.length - cy / self.s.px_per_m
            mat = self.cal.correct_height(np.array([[x, y]]))[0]
            pix = cv2.perspectiveTransform(np.array([[[cx, cy]]], np.float64), self.from_topdown).reshape(2)
            found.append(Candidate((float(mat[0]), float(mat[1])), (float(pix[0]), float(pix[1]))))
        return found


class YoloDetector:
    def __init__(self, cal: Calibration, settings: DetectorSettings):
        try:
            from ultralytics import YOLO
        except ImportError as e:
            raise SystemExit("YOLO needs the extra packages: run `uv sync --extra yolo` in tracker/") from e
        if not BALL_MODEL.exists():
            raise SystemExit(f"Ball model not found: {BALL_MODEL}")
        self.model = YOLO(str(BALL_MODEL))
        self.cal = cal
        self.s = settings
        self.last_threshold = 0
        self.last_view = None

    def detect(self, frame: np.ndarray) -> list[Candidate]:
        res = self.model(frame, imgsz=self.s.yolo_image_size, conf=self.s.yolo_confidence, verbose=False)[0]
        found = []
        m = self.s.edge_margin
        for box in res.boxes:
            x1, y1, x2, y2 = map(float, box.xyxy[0])
            w, h = x2 - x1, y2 - y1
            if h <= 0 or not 0.4 <= w / h <= 2.5:
                continue
            px = ((x1 + x2) / 2, (y1 + y2) / 2)
            x, y = self.cal.to_mat([px])[0]
            if not (m <= x <= self.cal.width - m and m <= y <= self.cal.length - m):
                continue
            found.append(Candidate((float(x), float(y)), px))
        return found


def make_detector(kind: str, cal: Calibration, settings: DetectorSettings):
    if kind == "yolo":
        return YoloDetector(cal, settings)
    return BlobDetector(cal, settings)
