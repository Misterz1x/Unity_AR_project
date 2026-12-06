"""Putt detection and launch estimation on the mat (pure numpy, unit-tested).

Mat coordinates (metres): x = right, y = along the mat towards the target.
Angle: degrees off the mat's long axis, + = to the right.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum

import numpy as np

from .settings import ShotSettings


@dataclass
class Launch:
    speed: float  # m/s at impact
    angle_deg: float  # + = right of the mat axis
    points: int  # ball positions used
    deceleration: float  # m/s^2 measured on the mat (>= 0)
    start: tuple[float, float]  # rest spot (m)
    timestamp: float  # time of impact (s, tracker clock)


def fit_launch(rest: tuple[float, float], times, positions, max_deceleration: float = 3.0) -> Launch:
    """Launch speed and direction from the rest spot and the ball positions after impact.

    Direction: straight line through the rest spot and all positions (least squares).
    Speed: distance along that line over time, s(t) = s0 + v t - d t^2 / 2 (d = deceleration on the mat,
    0 <= d <= max_deceleration), then the speed back at s = 0 (the rest spot, i.e. impact).
    """
    t = np.asarray(times, dtype=float)
    p = np.asarray(positions, dtype=float)
    if len(t) < 2 or p.shape != (len(t), 2):
        raise ValueError("need at least two positions")
    r = np.asarray(rest, dtype=float)

    # Direction: main axis of the points (rest spot included), pointing the way the ball moved.
    pts = np.vstack([r, p])
    centred = pts - pts.mean(axis=0)
    _, _, vt = np.linalg.svd(centred, full_matrices=False)
    direction = vt[0]
    if np.dot(p[-1] - r, direction) < 0:
        direction = -direction

    s = (p - r) @ direction
    t0 = t[0]
    tt = t - t0

    v, d, s0 = _fit_along(tt, s, max_deceleration)
    # Speed at the rest spot (s = 0): v_impact^2 = v^2 + 2 d s0 (s0 > 0 when the first point is past the spot).
    speed = math.sqrt(max(v * v + 2.0 * d * s0, 0.0))
    # Time back to impact: from s0 to 0 at about the mean speed.
    mean_speed = max((speed + v) / 2.0, 1e-6)
    impact = t0 - s0 / mean_speed

    angle = math.degrees(math.atan2(direction[0], direction[1]))
    return Launch(speed=speed, angle_deg=angle, points=len(t), deceleration=d,
                  start=(float(r[0]), float(r[1])), timestamp=impact)


def _fit_along(t: np.ndarray, s: np.ndarray, max_dec: float) -> tuple[float, float, float]:
    """Least squares s = s0 + v t - d t^2/2 with 0 <= d <= max_dec. Returns (v, d, s0)."""
    if len(t) >= 4 and np.ptp(t) > 1e-3:
        a = np.column_stack([np.ones_like(t), t, -0.5 * t * t])
        (s0, v, d), *_ = np.linalg.lstsq(a, s, rcond=None)
        if 0.0 <= d <= max_dec:
            return float(v), float(d), float(s0)
        d = float(np.clip(d, 0.0, max_dec))
        # Refit s0 and v with d fixed.
        b = s + 0.5 * d * t * t
        a2 = np.column_stack([np.ones_like(t), t])
        (s0, v), *_ = np.linalg.lstsq(a2, b, rcond=None)
        return float(v), d, float(s0)
    a2 = np.column_stack([np.ones_like(t), t])
    (s0, v), *_ = np.linalg.lstsq(a2, s, rcond=None)
    return float(v), 0.0, float(s0)


class State(Enum):
    SEARCHING = "searching"  # no ball at rest on the mat
    READY = "ready"  # ball at rest, waiting for the putt
    ROLLING = "rolling"  # putt started, collecting positions
    COOLDOWN = "cooldown"  # shot sent, waiting


@dataclass
class ShotTracker:
    """Feed it one frame at a time: update(t, candidates). Returns a Launch when a putt has been measured."""

    settings: ShotSettings = field(default_factory=ShotSettings)
    state: State = State.SEARCHING
    rest: tuple[float, float] | None = None
    message: str = ""  # why the last putt was rejected, for the status line

    def __post_init__(self):
        self._still: list[tuple[float, float]] = []
        self._rest_seen = 0.0
        self._times: list[float] = []
        self._points: list[tuple[float, float]] = []
        self._missing = 0
        self._cooldown_until = 0.0

    @property
    def trail(self) -> list[tuple[float, float]]:
        return list(self._points)

    def update(self, t: float, candidates: list[tuple[float, float]]) -> Launch | None:
        st = self.settings
        if self.state == State.COOLDOWN:
            if t >= self._cooldown_until:
                self._reset_rest()
            return None

        if self.state == State.ROLLING:
            return self._update_rolling(t, candidates)

        # SEARCHING / READY
        if self.state == State.READY and self.rest is not None:
            near = _nearest(candidates, self.rest)
            if near is not None:
                dist = _dist(near, self.rest)
                if dist <= st.rest_tolerance * 2:
                    self._rest_seen = t
                    return None
                if dist >= st.start_distance and dist <= st.gate:
                    self._start_rolling(t, near)
                    return None
            if t - self._rest_seen > st.lost_rest_timeout:
                self._reset_rest()
            return None

        # SEARCHING: wait for a ball that stays still.
        if len(candidates) != 1:
            self._still.clear()
            return None
        c = candidates[0]
        if self._still and _dist(c, self._still[0]) > st.rest_tolerance:
            self._still.clear()
        self._still.append(c)
        if len(self._still) >= st.rest_frames:
            arr = np.asarray(self._still)
            self.rest = (float(arr[:, 0].mean()), float(arr[:, 1].mean()))
            self._rest_seen = t
            self.state = State.READY
            self.message = ""
        return None

    def _start_rolling(self, t: float, p: tuple[float, float]) -> None:
        self.state = State.ROLLING
        self._times = [t]
        self._points = [p]
        self._missing = 0

    def _update_rolling(self, t: float, candidates) -> Launch | None:
        st = self.settings
        predicted = self._predict(t)
        near = _nearest(candidates, predicted)
        if near is not None and _dist(near, predicted) <= st.gate:
            self._times.append(t)
            self._points.append(near)
            self._missing = 0
        else:
            self._missing += 1

        done = (
            self._missing >= st.missing_frames
            or len(self._points) >= st.max_points
            or t - self._times[0] > st.max_duration
            or self._stopped()
        )
        if not done:
            return None
        return self._finish(t)

    def _predict(self, t: float) -> tuple[float, float]:
        if len(self._points) >= 2:
            (t1, p1), (t2, p2) = (self._times[-2], self._points[-2]), (self._times[-1], self._points[-1])
            dt = max(t2 - t1, 1e-3)
            k = (t - t2) / dt
            return (p2[0] + (p2[0] - p1[0]) * k, p2[1] + (p2[1] - p1[1]) * k)
        return self._points[-1]

    def _stopped(self) -> bool:
        if len(self._points) < 5:
            return False
        dt = self._times[-1] - self._times[-5]
        return dt > 0 and _dist(self._points[-1], self._points[-5]) / dt < self.settings.stop_speed

    def _finish(self, t: float) -> Launch | None:
        st = self.settings
        self.state = State.COOLDOWN
        self._cooldown_until = t + st.cooldown
        if len(self._points) < st.min_points:
            self.message = f"Putt not measured: ball seen in only {len(self._points)} frames."
            return None
        launch = fit_launch(self.rest, self._times, self._points, st.max_deceleration)
        if not st.min_speed <= launch.speed <= st.max_speed:
            self.message = f"Putt ignored: speed {launch.speed:.2f} m/s out of range."
            return None
        if abs(launch.angle_deg) > st.max_angle:
            self.message = f"Putt ignored: {launch.angle_deg:.0f} deg off the mat axis."
            return None
        self.message = ""
        return launch

    def _reset_rest(self) -> None:
        self.state = State.SEARCHING
        self.rest = None
        self._still.clear()
        self._points = []
        self._times = []


def _dist(a, b) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _nearest(candidates, target):
    if not candidates:
        return None
    return min(candidates, key=lambda c: _dist(c, target))
