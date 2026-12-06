"""Synthetic putts: known speed, angle and mat deceleration, 30 fps, 1-2 mm position noise.
Targets from CLAUDE.md: speed +-10 %, direction +-1 deg."""

import math

import numpy as np
import pytest

from ball_tracker.settings import ShotSettings
from ball_tracker.shot import ShotTracker, State, fit_launch

FPS = 30.0


def roll(speed, angle_deg, decel=0.8, fps=FPS, n=12, noise=0.0015, rest=(0.31, 0.25), first_delay=0.4, seed=1):
    """Positions after impact; the first frame comes `first_delay` of a frame after the impact."""
    rng = np.random.default_rng(seed)
    a = math.radians(angle_deg)
    d = np.array([math.sin(a), math.cos(a)])
    times, pts = [], []
    for i in range(n):
        t = (i + first_delay) / fps
        v_end = speed - decel * t
        if v_end <= 0:
            break
        s = speed * t - 0.5 * decel * t * t
        pts.append(np.asarray(rest) + d * s + rng.normal(0, noise, 2))
        times.append(10.0 + t)
    return times, pts


@pytest.mark.parametrize("speed", [1.05, 1.48, 1.82, 2.34, 3.5])
@pytest.mark.parametrize("angle", [-3.0, 0.0, 2.0])
def test_fit_recovers_speed_and_angle(speed, angle):
    rest = (0.31, 0.25)
    # Only what a 0.8 m measuring zone would see.
    times, pts = roll(speed, angle, rest=rest)
    keep = [i for i, p in enumerate(pts) if p[1] - rest[1] < 0.8]
    launch = fit_launch(rest, [times[i] for i in keep], [pts[i] for i in keep])
    assert launch.speed == pytest.approx(speed, rel=0.05)
    assert launch.angle_deg == pytest.approx(angle, abs=0.5)


def test_impact_time_is_before_first_frame():
    times, pts = roll(2.0, 0.0, noise=0.0)
    launch = fit_launch((0.31, 0.25), times, pts)
    assert launch.timestamp == pytest.approx(10.0, abs=0.01)


def test_negative_deceleration_is_clamped():
    # Constant speed with noise could fit a slight speed-up; the fit must not report that.
    times, pts = roll(1.5, 0.0, decel=0.0, noise=0.002, seed=7)
    launch = fit_launch((0.31, 0.25), times, pts)
    assert launch.deceleration >= 0.0
    assert launch.speed == pytest.approx(1.5, rel=0.05)


def feed(tracker, t, positions):
    out = None
    for p in positions:
        r = tracker.update(t, [p] if p is not None else [])
        out = r or out
        t += 1 / FPS
    return out, t


def test_tracker_full_putt():
    rest = (0.31, 0.25)
    tracker = ShotTracker(ShotSettings())
    _, t = feed(tracker, 0.0, [rest] * 10)
    assert tracker.state == State.READY

    # Club over the ball for a moment: no detections, the rest spot is kept.
    _, t = feed(tracker, t, [None] * 5)
    assert tracker.state == State.READY

    times, pts = roll(2.0, 1.5, rest=rest, noise=0.001)
    launch = None
    for tt, p in zip(times, pts):
        if p[1] > 1.8:
            break
        launch = tracker.update(t + (tt - 10.0), [tuple(p)]) or launch
    # Ball leaves the mat: missing frames end the measurement.
    t_end = t + 1.0
    for i in range(5):
        launch = tracker.update(t_end + i / FPS, []) or launch

    assert launch is not None
    assert launch.speed == pytest.approx(2.0, rel=0.07)
    assert launch.angle_deg == pytest.approx(1.5, abs=0.7)
    assert tracker.state == State.COOLDOWN


def test_small_nudge_is_not_a_putt():
    rest = (0.31, 0.25)
    tracker = ShotTracker(ShotSettings())
    _, t = feed(tracker, 0.0, [rest] * 10)
    # Ball pushed 2 cm and left there.
    moved = (0.31, 0.27)
    launch, _ = feed(tracker, t, [moved] * 10)
    assert launch is None
