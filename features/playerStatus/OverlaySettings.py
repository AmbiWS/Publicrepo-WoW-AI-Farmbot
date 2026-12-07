"""Сохраняемые настройки текста; координаты — экранные координаты Qt."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

SETTINGS_PATH = Path(__file__).resolve().parents[2] / "runtime/overlay-settings.json"


@dataclass(frozen=True)
class OverlaySettings:
    x: int = 515
    y: int = 650
    width: int = 420
    height: int = 100
    font_family: str = "Consolas"
    font_size: int = 10
    line_spacing: int = 2

    def __post_init__(self) -> None:
        for name, (minimum, maximum) in SETTING_LIMITS.items():
            value = getattr(self, name)
            if type(value) is not int or not minimum <= value <= maximum:
                raise ValueError(f"Недопустимое значение настройки {name}: {value}")
        if not isinstance(self.font_family, str) or not self.font_family.strip():
            raise ValueError("Имя шрифта не должно быть пустым")


SETTING_LIMITS = {
    "x": (-10000, 10000), "y": (-10000, 10000),
    "width": (100, 3000), "height": (50, 1500),
    "font_size": (6, 48), "line_spacing": (0, 30),
}


def load_settings(path: Path = SETTINGS_PATH) -> OverlaySettings:
    """Нет файла или он повреждён — используем рабочие исходные параметры."""
    try:
        return OverlaySettings(**json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return OverlaySettings()


def save_settings(settings: OverlaySettings, path: Path = SETTINGS_PATH) -> None:
    """Атомарная замена не оставит частично записанный JSON при сбое."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    try:
        temporary.write_text(json.dumps(asdict(settings), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
