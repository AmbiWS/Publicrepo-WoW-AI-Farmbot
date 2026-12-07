"""Прозрачный слой Qt для рамок и асинхронное управление детектором."""

import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import win32con
import win32gui
from pywintypes import error as WindowsError
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from .EnemyDetector import Detection, EnemyDetector

RESULT_MAX_AGE_SECONDS = 0.5
BOX_COLOR = QColor(255, 165, 0)


class EnemyOverlay(QWidget):
    """Рисует рамки поверх клиентской области активного окна игры."""

    def __init__(self, window_name: str) -> None:
        super().__init__()
        self._window_name = window_name
        self._detections: tuple[Detection, ...] = ()
        self._frame_size = (1, 1)
        self._native_geometry = None
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

    def sync_to_game(self) -> bool:
        """Следует за игрой, скрывается при сворачивании и переключении окон."""
        try:
            hwnd = win32gui.FindWindow(None, self._window_name)
            if (
                not hwnd
                or not win32gui.IsWindowVisible(hwnd)
                or win32gui.IsIconic(hwnd)
                or win32gui.GetForegroundWindow() != hwnd
            ):
                self.hide()
                self._native_geometry = None
                return False
            left, top = win32gui.ClientToScreen(hwnd, (0, 0))
            _, _, width, height = win32gui.GetClientRect(hwnd)
            if width <= 0 or height <= 0:
                self.hide()
                self._native_geometry = None
                return False

            geometry = (left, top, width, height)
            if geometry != self._native_geometry or not self.isVisible():
                self.show()
                # Win32 задаёт физические координаты; Qt сам учитывает DPI окна.
                win32gui.SetWindowPos(
                    int(self.winId()), win32con.HWND_TOPMOST,
                    left, top, width, height,
                    win32con.SWP_NOACTIVATE | win32con.SWP_SHOWWINDOW,
                )
                self._native_geometry = geometry
            return True
        except WindowsError:
            # Окно игры могло закрыться между проверкой и запросом координат.
            self.hide()
            self._native_geometry = None
            return False

    def set_detections(
        self, detections: tuple[Detection, ...], frame_size: tuple[int, int]
    ) -> None:
        self._detections = detections
        self._frame_size = frame_size
        self.update()

    def clear_detections(self) -> None:
        if self._detections:
            self._detections = ()
            self.update()

    def paintEvent(self, event) -> None:
        if not self._detections:
            return
        frame_width, frame_height = self._frame_size
        if frame_width <= 0 or frame_height <= 0:
            return
        scale_x = self.width() / frame_width
        scale_y = self.height() / frame_height
        painter = QPainter(self)
        painter.setPen(QPen(BOX_COLOR, 2))
        painter.setFont(QFont("Consolas", 10, QFont.Weight.Bold))
        for detection in self._detections:
            x1, y1, x2, y2 = detection.box
            rect = QRectF(
                x1 * scale_x, y1 * scale_y,
                (x2 - x1) * scale_x, (y2 - y1) * scale_y,
            )
            painter.drawRect(rect)
            painter.drawText(
                round(rect.left()), max(16, round(rect.top()) - 5),
                f"{detection.label}: {detection.confidence:.0%}",
            )
        painter.end()


class EnemyOverlayController:
    """Единственный поток модели, без очереди кадров и доступа к Qt из worker."""

    def __init__(self, overlay: EnemyOverlay, model_path: Path, **model_options) -> None:
        self._overlay = overlay
        self._worker = ThreadPoolExecutor(max_workers=1)
        self._loading = self._worker.submit(EnemyDetector, model_path, **model_options)
        self._detector = None
        self._prediction = None
        self._prediction_size = (1, 1)
        self._current_size = (1, 1)
        self._submitted_at = 0.0
        self._displayed_at = 0.0
        self._latest_detections: tuple[Detection, ...] = ()
        self._paused = False
        self._discard_prediction = False

    def set_paused(self, paused: bool) -> None:
        """Пауза YOLO на весь цикл выбранной цели; старые рамки не используем."""
        if paused == self._paused:
            return
        self._paused = paused
        self._discard_prediction = self._prediction is not None
        self._latest_detections = ()
        self._displayed_at = 0.0
        self._overlay.clear_detections()

    def refresh(self, image: np.ndarray | None) -> None:
        """Вызывается из GUI-потока, даже когда новых кадров нет."""
        visible = self._overlay.sync_to_game()
        now = time.monotonic()
        if image is not None:
            self._current_size = (image.shape[1], image.shape[0])
        if self._detector is None and self._loading.done():
            self._detector = self._loading.result()

        if self._prediction is not None and self._prediction.done():
            detections = self._prediction.result()
            self._prediction = None
            if (
                visible and not self._paused and not self._discard_prediction
                and self._prediction_size == self._current_size
                and now - self._submitted_at <= RESULT_MAX_AGE_SECONDS
            ):
                self._overlay.set_detections(detections, self._prediction_size)
                self._displayed_at = self._submitted_at
                self._latest_detections = detections
            self._discard_prediction = False

        if not visible or now - self._displayed_at > RESULT_MAX_AGE_SECONDS:
            self._overlay.clear_detections()
            self._latest_detections = ()
        if self._prediction_size != self._current_size:
            self._overlay.clear_detections()
            self._latest_detections = ()

        if not self._paused and visible and image is not None and self._detector is not None and self._prediction is None:
            self._prediction_size = self._current_size
            self._submitted_at = now
            self._prediction = self._worker.submit(self._detector.detect, image)

    def latest_result(self) -> tuple[tuple[Detection, ...], tuple[int, int], float]:
        """Результат для логики бота; время относится к подаче кадра, не к завершению YOLO.

        Вызывать после refresh() в GUI-потоке. Контроллер бота отдельно
        проверяет возраст результата по своему более строгому порогу.
        """
        return self._latest_detections, self._current_size, self._displayed_at

    def close(self) -> None:
        self._worker.shutdown(wait=True, cancel_futures=True)
