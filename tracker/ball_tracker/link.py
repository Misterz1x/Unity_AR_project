"""UDP link to Unity (localhost).

-> port 5005  JSON, one message per datagram:
     {"type": "shot", "speed": 1.82, "angle": -0.6, "points": 9, "deceleration": 0.7, "time": 12.345}
     {"type": "status", "state": "ready", "fps": 29.8, "message": "..."}
-> port 5006  JPEG preview of the camera with the mat and ball drawn in
<- port 5007  anything = heartbeat from Unity (used with --exit-without-unity)
"""

from __future__ import annotations

import json
import socket
import time

import cv2
import numpy as np

from .settings import LinkSettings

MAX_DATAGRAM = 60000


class UnityLink:
    def __init__(self, s: LinkSettings):
        self.s = s
        self.out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.control = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.control.bind((s.host, s.control_port))
        self.control.setblocking(False)
        self.last_heartbeat = time.perf_counter()
        self._frame = 0

    def send(self, message: dict) -> None:
        self.out.sendto(json.dumps(message).encode("utf-8"), (self.s.host, self.s.port))

    def send_preview(self, image: np.ndarray) -> None:
        self._frame += 1
        if self._frame % self.s.preview_every:
            return
        h, w = image.shape[:2]
        if w > self.s.preview_width:
            image = cv2.resize(image, (self.s.preview_width, int(h * self.s.preview_width / w)),
                               interpolation=cv2.INTER_AREA)
        for quality in (75, 55, 35):
            ok, jpg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
            if ok and len(jpg) <= MAX_DATAGRAM:
                self.out.sendto(jpg.tobytes(), (self.s.host, self.s.preview_port))
                return

    def unity_alive(self) -> bool:
        while True:
            try:
                self.control.recv(1024)
                self.last_heartbeat = time.perf_counter()
            except (BlockingIOError, ConnectionResetError):
                break
        return time.perf_counter() - self.last_heartbeat < self.s.heartbeat_timeout

    def close(self) -> None:
        self.out.close()
        self.control.close()
