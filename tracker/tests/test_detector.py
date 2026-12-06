"""BlobDetector on a synthetic camera image: dark mat seen at an angle, white ball, white tape at the corners."""

import cv2
import numpy as np
import pytest

from ball_tracker.calibration import Calibration
from ball_tracker.detector import BlobDetector
from ball_tracker.settings import DetectorSettings

W, L = 0.62, 1.20
IMAGE = (1280, 720)
CORNERS = [(420, 690), (900, 680), (820, 60), (470, 70)]  # near-left, near-right, far-right, far-left


def scene(ball_mat, blur_px=0):
    cal = Calibration(image_size=IMAGE, image_points=CORNERS, width=W, length=L)
    img = np.full((IMAGE[1], IMAGE[0], 3), 90, np.uint8)  # grey floor
    cv2.fillPoly(img, [np.int32(CORNERS)], (25, 25, 25))  # black mat
    for c in CORNERS:  # white tape at the corners
        cv2.circle(img, c, 10, (255, 255, 255), -1)
    centre = cal.to_image([ball_mat])[0]
    # Ball radius in pixels from the local scale.
    edge = cal.to_image([(ball_mat[0] + 0.02135, ball_mat[1])])[0]
    r = np.linalg.norm(edge - centre)
    if blur_px:
        for k in np.linspace(-blur_px / 2, blur_px / 2, 9):
            cv2.circle(img, (int(round(centre[0])), int(round(centre[1] - k))), int(round(r)), (240, 240, 240), -1)
    else:
        cv2.circle(img, (int(round(centre[0])), int(round(centre[1]))), int(round(r)), (240, 240, 240), -1)
    return cal, img


@pytest.mark.parametrize("ball", [(0.31, 0.20), (0.15, 0.60), (0.45, 1.00)])
def test_finds_ball_only(ball):
    cal, img = scene(ball)
    found = BlobDetector(cal, DetectorSettings()).detect(img)
    assert len(found) == 1
    x, y = found[0].mat
    assert x == pytest.approx(ball[0], abs=0.006)
    assert y == pytest.approx(ball[1], abs=0.006)


def test_motion_blurred_ball_is_found():
    cal, img = scene((0.31, 0.5), blur_px=25)
    found = BlobDetector(cal, DetectorSettings()).detect(img)
    assert len(found) == 1
    assert found[0].mat[0] == pytest.approx(0.31, abs=0.01)


def test_ball_to_image_undoes_height_correction():
    cal = Calibration(image_size=IMAGE, image_points=CORNERS, width=W, length=L, camera_height=1.22)
    pixels = np.array([[450.0, 650.0], [800.0, 100.0], [640.0, 360.0]])
    back = cal.ball_to_image(cal.to_mat(pixels))
    assert np.allclose(back, pixels, atol=0.05)
