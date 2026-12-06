"""All tunable numbers in one place. Units: metres, seconds, m/s."""

from dataclasses import dataclass
from pathlib import Path

TRACKER_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = TRACKER_DIR.parent
CALIBRATION_FILE = TRACKER_DIR / "calibration.json"
BALL_MODEL = REPO_DIR / "models" / "golf_ball_yolo26x_v2.pt"

BALL_DIAMETER = 0.0427


@dataclass
class CameraSettings:
    index: int = 0
    width: int = 1280
    height: int = 720
    fps: int = 30  # asked for; the camera may give less (see `probe`)
    exposure: float | None = None  # manual exposure (log2 seconds: -6 = 1/64 s); None = automatic. Not all webcams obey
    backend: str = "msmf"  # Windows: msmf (Sandberg 1080 HD: 30 fps) or dshow (same webcam: 25 fps)


@dataclass
class DetectorSettings:
    px_per_m: float = 1000.0  # resolution of the top-down mat image (1 px = 1 mm)
    edge_margin: float = 0.03  # ignore this much along the mat edges (tape marks, mat border)
    threshold: int = 0  # brightness 0..255 for "white"; 0 = automatic (Otsu)
    min_brightness: int = 110  # automatic threshold never goes below this
    min_diameter_factor: float = 0.55  # blob diameter vs. ball diameter (motion blur makes it longer, not smaller)
    max_diameter_factor: float = 3.0
    min_fill: float = 0.45  # blob area / bounding ellipse area
    yolo_confidence: float = 0.30
    yolo_image_size: int = 640


@dataclass
class ShotSettings:
    rest_frames: int = 8  # ball must be still this many frames to be "ready"
    rest_tolerance: float = 0.004  # m
    start_distance: float = 0.015  # ball moved this far from its rest spot -> putt started
    gate: float = 0.25  # m, how far from the prediction a detection may be while rolling
    max_points: int = 25
    max_duration: float = 1.5  # s
    missing_frames: int = 3  # end of the measurement after this many frames without the ball
    stop_speed: float = 0.05  # m/s, slower = stopped
    min_points: int = 3
    min_speed: float = 0.1  # m/s, slower is ignored (nudged ball)
    max_speed: float = 8.0
    max_angle: float = 45.0  # degrees off the mat axis
    max_deceleration: float = 3.0  # m/s^2, limit for the fit
    cooldown: float = 1.0  # s after a shot before a new ball is accepted
    lost_rest_timeout: float = 8.0  # s the rest spot is kept while the ball is hidden (club over it)


@dataclass
class LinkSettings:
    host: str = "127.0.0.1"
    port: int = 5005  # shots and status -> Unity
    preview_port: int = 5006  # JPEG preview -> Unity
    control_port: int = 5007  # heartbeat <- Unity
    preview_width: int = 640
    preview_every: int = 2  # send every n-th frame
    heartbeat_timeout: float = 3.0  # s; with --exit-without-unity the tracker quits after this
