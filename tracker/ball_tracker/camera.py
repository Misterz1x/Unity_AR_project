"""Webcam capture in a background thread, every frame with its capture time."""

from __future__ import annotations

import queue
import sys
import threading
import time

import cv2
import numpy as np

from .settings import CameraSettings

BACKENDS = {"msmf": cv2.CAP_MSMF, "dshow": cv2.CAP_DSHOW, "any": cv2.CAP_ANY}


def open_capture(s: CameraSettings) -> cv2.VideoCapture:
    backend = BACKENDS[s.backend] if sys.platform == "win32" else cv2.CAP_ANY
    cap = cv2.VideoCapture(s.index, backend)
    if not cap.isOpened():
        raise SystemExit(f"Camera {s.index} could not be opened (is another program using it?).")
    if backend == cv2.CAP_DSHOW:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))  # high resolution + fps over USB
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, s.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, s.height)
    cap.set(cv2.CAP_PROP_FPS, s.fps)
    if s.exposure is not None:
        cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)  # manual (DirectShow convention)
        cap.set(cv2.CAP_PROP_EXPOSURE, s.exposure)
    return cap


class Camera:
    """Reads frames continuously. frames() yields (time, frame) in order; latest() gives the newest frame."""

    def __init__(self, s: CameraSettings):
        self.settings = s
        self.cap = open_capture(s)
        self.size = (int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
        self._queue: queue.Queue[tuple[float, np.ndarray]] = queue.Queue(maxsize=8)
        self._latest: np.ndarray | None = None
        self._running = True
        self.dropped = 0
        self._thread = threading.Thread(target=self._read, daemon=True)
        self._thread.start()

    def _read(self) -> None:
        while self._running:
            ok, frame = self.cap.read()
            t = time.perf_counter()
            if not ok:
                time.sleep(0.01)
                continue
            self._latest = frame
            try:
                self._queue.put_nowait((t, frame))
            except queue.Full:  # processing too slow: drop the oldest frame
                try:
                    self._queue.get_nowait()
                    self.dropped += 1
                except queue.Empty:
                    pass
                self._queue.put_nowait((t, frame))

    def next(self, timeout: float = 1.0) -> tuple[float, np.ndarray] | None:
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def latest(self) -> np.ndarray | None:
        return self._latest

    def close(self) -> None:
        self._running = False
        self._thread.join(timeout=1.0)
        self.cap.release()


def probe(index: int, backend: str) -> None:
    """Tries common modes and prints what the camera really delivers."""
    modes = [(1920, 1080, 30), (1920, 1080, 60), (1280, 720, 30), (1280, 720, 60), (640, 480, 60), (640, 480, 120)]
    print(f"Camera {index} ({backend}):")
    for w, h, fps in modes:
        cap = open_capture(CameraSettings(index=index, width=w, height=h, fps=fps, backend=backend))
        got = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
        for _ in range(5):  # warm up
            cap.read()
        n, start = 0, time.perf_counter()
        while time.perf_counter() - start < 2.0:
            ok, _ = cap.read()
            n += ok
        measured = n / (time.perf_counter() - start)
        exposure = cap.get(cv2.CAP_PROP_EXPOSURE)
        cap.release()
        print(f"  asked {w}x{h}@{fps:<3}  got {got[0]}x{got[1]}  measured {measured:5.1f} fps  exposure {exposure}")
    print("Fps can drop in dim light (automatic exposure gets longer): light the mat well.")
