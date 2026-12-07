"""Распознавание полосок HP/маны и диагностическая разметка BGR-кадров."""

from typing import NamedTuple

import cv2
import numpy as np

if __package__:
    from .ImageRegions import Color, Region, is_valid_region
else:
    from ImageRegions import Color, Region, is_valid_region

HP_REGION: Region = (518, 718, 118, 8)
MANA_REGION: Region = (518, 728, 118, 8)
HP_COLOR_MIN: Color = (35, 80, 50)
HP_COLOR_MAX: Color = (85, 255, 255)
# Более узкий диапазон исключает голубые и малонасыщенные блики.
# Пороги требуют калибровки под конкретную текстуру полоски.
MANA_COLOR_MIN: Color = (105, 140, 50)
MANA_COLOR_MAX: Color = (130, 255, 255)
MANA_MIN_COLUMN_FILL = 0.6


class PlayerStatus(NamedTuple):
    hp: float
    mana: float


def get_bar_percentage(
    image: np.ndarray,
    region: Region,
    color_min: Color,
    color_max: Color,
    *,
    min_column_fill: float = 0.0,
) -> float:
    """Считает столбцы с нужной долей цветных пикселей; неполная область — 0.
    По умолчанию достаточно одного пикселя, как в исходном алгоритме.
    """
    if not 0.0 <= min_column_fill <= 1.0:
        raise ValueError("min_column_fill должен быть в диапазоне от 0 до 1")
    if not is_valid_region(image, region):
        return 0.0
    x, y, width, height = region
    bar = image[y:y + height, x:x + width]
    hsv = cv2.cvtColor(bar, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(
        hsv,
        np.array(color_min, dtype=np.uint8),
        np.array(color_max, dtype=np.uint8),
    )
    matching_pixels = mask > 0
    filled_columns = np.any(matching_pixels, axis=0) & (
        np.mean(matching_pixels, axis=0) >= min_column_fill
    )
    percentage = np.count_nonzero(filled_columns) / width * 100
    return round(float(percentage), 1)


def analyze_status(image: np.ndarray) -> PlayerStatus:
    """Распознаёт HP и ману, не изменяя исходное изображение."""
    return PlayerStatus(
        hp=get_bar_percentage(image, HP_REGION, HP_COLOR_MIN, HP_COLOR_MAX),
        mana=get_bar_percentage(
            image,
            MANA_REGION,
            MANA_COLOR_MIN,
            MANA_COLOR_MAX,
            min_column_fill=MANA_MIN_COLUMN_FILL,
        ),
    )


def draw_status(image: np.ndarray, status: PlayerStatus) -> np.ndarray:
    """Добавляет рамки и значения непосредственно в переданный кадр."""
    bars = (
        (HP_REGION, (0, 255, 0), "HP", status.hp, (20, 40)),
        (MANA_REGION, (255, 0, 0), "Mana", status.mana, (20, 75)),
    )
    for region, color, label, percentage, position in bars:
        x, y, width, height = region
        cv2.rectangle(image, (x, y), (x + width, y + height), color, 1)
        cv2.putText(
            image,
            f"{label}: {percentage:.1f}%",
            position,
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            color,
            2,
        )
    return image


def analyze_interface(image: np.ndarray) -> tuple[np.ndarray, float, float]:
    """Сохраняет прежний интерфейс анализа с разметкой исходного кадра."""
    status = analyze_status(image)
    return draw_status(image, status), status.hp, status.mana
