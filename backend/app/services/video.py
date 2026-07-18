from __future__ import annotations

import statistics
import threading
import time
from collections import deque
from pathlib import Path

from ..config import settings
from .state import runtime_state


class VideoWorker:
    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._frame_lock = threading.Lock()
        self._latest_jpeg: bytes | None = None

    def start(self) -> None:
        if not settings.video_enabled or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="rein-video", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)

    def latest_jpeg(self) -> bytes | None:
        with self._frame_lock:
            return self._latest_jpeg

    @staticmethod
    def _source():
        return int(settings.camera_source) if settings.camera_source.isdigit() else settings.camera_source

    def _run(self) -> None:
        try:
            import cv2
            import numpy as np
            from ultralytics import YOLO
        except ImportError:
            runtime_state.update_video_status("dependencies_missing")
            return

        model_path = settings.yolo_model
        if model_path.endswith(".pt") and ("/" in model_path or "\\" in model_path):
            if not Path(model_path).exists():
                runtime_state.update_video_status("model_missing")
                return

        runtime_state.update_video_status("opening")
        capture = cv2.VideoCapture(self._source())
        if not capture.isOpened():
            runtime_state.update_video_status("camera_error")
            return

        try:
            model = YOLO(model_path)
            smoothed_counts: deque[int] = deque(maxlen=5)
            runtime_state.update_video_status("online")
            while not self._stop.is_set():
                ok, frame = capture.read()
                if not ok:
                    runtime_state.update_video_status("stream_error")
                    time.sleep(0.2)
                    continue

                result = model.track(
                    frame,
                    persist=True,
                    tracker="bytetrack.yaml",
                    conf=settings.yolo_confidence,
                    classes=list(settings.yolo_class_ids),
                    verbose=False,
                )[0]
                height, width = frame.shape[:2]
                roi = np.array(
                    [[int(x * width), int(y * height)] for x, y in settings.tunnel_roi],
                    dtype=np.int32,
                )
                active_ids: list[int] = []
                boxes = result.boxes
                if boxes is not None and len(boxes) > 0:
                    ids = boxes.id.int().cpu().tolist() if boxes.id is not None else list(range(len(boxes)))
                    coordinates = boxes.xyxy.cpu().tolist()
                    for track_id, (x1, y1, x2, y2) in zip(ids, coordinates):
                        center = ((x1 + x2) / 2, (y1 + y2) / 2)
                        if cv2.pointPolygonTest(roi, center, False) >= 0:
                            active_ids.append(int(track_id))

                smoothed_counts.append(len(active_ids))
                vehicle_count = int(statistics.median(smoothed_counts))
                runtime_state.update_vehicle_count(vehicle_count, active_ids, "online")

                annotated = result.plot()
                cv2.polylines(annotated, [roi], True, (0, 210, 255), 2)
                cv2.putText(
                    annotated,
                    f"Vehicles in tunnel: {vehicle_count}",
                    (18, 32),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 210, 255),
                    2,
                    cv2.LINE_AA,
                )
                encoded, jpeg = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 82])
                if encoded:
                    with self._frame_lock:
                        self._latest_jpeg = jpeg.tobytes()
        except Exception:
            runtime_state.update_video_status("inference_error")
        finally:
            capture.release()


video_worker = VideoWorker()
