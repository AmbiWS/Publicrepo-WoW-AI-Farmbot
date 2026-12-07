"""Общие типы и границы областей анализа в исходном BGR-кадре."""

import numpy as np

Region = tuple[int, int, int, int]  # x, y, width, height.
Color = tuple[int, int, int]  # HSV OpenCV: H=0..179, S/V=0..255.


def is_valid_region(image: np.ndarray, region: Region | None) -> bool:
    """True, только если трёхканальный кадр полностью содержит непустую область.

    Неполную область нельзя молча обрезать: изменится знаменатель процента HP,
    а пустой срез вызовет ошибку cvtColor вместо неизвестного результата.
    """
    if region is None or image.ndim != 3 or image.shape[2] != 3:
        return False
    x, y, width, height = region
    return (
        x >= 0 and y >= 0 and width > 0 and height > 0
        and x + width <= image.shape[1] and y + height <= image.shape[0]
    )
