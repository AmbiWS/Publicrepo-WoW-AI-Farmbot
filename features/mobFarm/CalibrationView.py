"""Отображение кадра и пяти областей без изменения исходного изображения."""

from dataclasses import dataclass

import cv2
import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PyQt6.QtWidgets import QWidget
from utils.ImageRegions import Region
from . import MonsterHealthAnalyzer as health
from . import SkillRangeAnalyzer as skill
from . import FacingAnalyzer as facing


@dataclass(frozen=True)
class PreviewRegion:
    name: str
    region: Region
    color: QColor
    configured: bool


def preview_regions() -> tuple[PreviewRegion, ...]:
    """Примеры видны даже до настройки; в анализ они не передаются."""
    return (
        PreviewRegion("MONSTER_HP_REGION", health.MONSTER_HP_REGION or (1285, 714, 118, 8), QColor("lime"), health.MONSTER_HP_REGION is not None),
        PreviewRegion("TARGET_MARKER_REGION", health.TARGET_MARKER_REGION or (1283, 693, 120, 2), QColor("cyan"), health.TARGET_MARKER_REGION is not None),
        PreviewRegion("SKILL_NUMBER_REGION", skill.SKILL_NUMBER_REGION or (530, 974, 12, 14), QColor("magenta"), skill.SKILL_NUMBER_REGION is not None),
        PreviewRegion("FACING_ERROR_REGION", facing.FACING_ERROR_REGION or (650, 300, 620, 35), QColor("#b59cff"), facing.FACING_ERROR_REGION is not None),
    )


class RegionView(QWidget):
    """Показывает кадр с рамками, сохраняя координаты исходного изображения."""

    pixel_hovered = pyqtSignal(int, int, int, int, int)

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(640, 360)
        self.setMouseTracking(True)
        self._frame: np.ndarray | None = None
        self._image = QImage()
        self.text_region: Region | None = None

    def set_frame(self, image: np.ndarray) -> None:
        self._frame = image
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        height, width = rgb.shape[:2]
        self._image = QImage(rgb.data, width, height, rgb.strides[0], QImage.Format.Format_RGB888).copy()
        self.update()

    def image_rect(self) -> QRectF:
        if self._image.isNull():
            return QRectF()
        size = self._image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2, size.width(), size.height())

    def sample_pixel(self, position: QPointF) -> tuple[int, int, int, int, int] | None:
        rect = self.image_rect()
        if self._frame is None or rect.isEmpty() or not rect.contains(position):
            return None
        height, width = self._frame.shape[:2]
        x = min(width - 1, int((position.x() - rect.left()) * width / rect.width()))
        y = min(height - 1, int((position.y() - rect.top()) * height / rect.height()))
        hsv = cv2.cvtColor(self._frame[y:y + 1, x:x + 1], cv2.COLOR_BGR2HSV)[0, 0]
        return x, y, int(hsv[0]), int(hsv[1]), int(hsv[2])

    def mouseMoveEvent(self, event) -> None:
        pixel = self.sample_pixel(event.position())
        if pixel is not None:
            self.pixel_hovered.emit(*pixel)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#e8eef5"))
        destination = self.image_rect()
        if destination.isEmpty():
            painter.setPen(QColor("#6b7a90"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Ожидание кадра игры…")
            painter.end()
            return
        painter.drawImage(destination, self._image)
        scale_x = destination.width() / self._image.width()
        scale_y = destination.height() / self._image.height()
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        regions = preview_regions()
        if self.text_region is not None:
            regions += (PreviewRegion("OVERLAY_TEXT", self.text_region, QColor("orange"), True),)
        for item in regions:
            x, y, width, height = item.region
            pen = QPen(item.color, 2)
            if not item.configured or item.name == "OVERLAY_TEXT":
                pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            rect = QRectF(destination.left() + x * scale_x, destination.top() + y * scale_y, width * scale_x, height * scale_y)
            painter.drawRect(rect)
            if item.name == "OVERLAY_TEXT":
                painter.fillRect(rect.adjusted(2, 2, -2, -2), QColor(255, 165, 0, 24))
            names = {"MONSTER_HP_REGION": "1 · HP монстра", "TARGET_MARKER_REGION": "2 · Маркер цели",
                     "SKILL_NUMBER_REGION": "3 · Цифра умения", "OVERLAY_TEXT": "4 · Текст оверлея",
                     "FACING_ERROR_REGION": "5 · Цель за спиной"}
            label = f"{names[item.name]} {item.region}" + (" [пример]" if not item.configured else "")
            painter.drawText(QPointF(max(destination.left(), rect.left()), max(destination.top() + 16, rect.top() - 5)), label)
        painter.end()


