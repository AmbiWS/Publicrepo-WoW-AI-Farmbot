"""Редактор положения и оформления текста для режима настройки."""

from PyQt6.QtCore import QPoint, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QFontComboBox, QGridLayout, QLabel,
    QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)
import win32api
import win32gui

from utils.WindowCapture import GAME_WINDOW_NAME
from .OverlaySettings import OverlaySettings, SETTING_LIMITS, load_settings, save_settings
from .StatusOverlay import StatusOverlay


class OverlaySettingsPanel(QWidget):
    settings_changed = pyqtSignal()

    def __init__(self, preview: StatusOverlay) -> None:
        super().__init__()
        self._preview = preview
        self._live_preview: StatusOverlay | None = None
        self._settings = load_settings()
        self._fields: dict[str, QSpinBox] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        position = QGridLayout()
        layout.addLayout(position)
        for index, (name, label) in enumerate((("x", "X на экране"), ("y", "Y на экране"), ("width", "Ширина"), ("height", "Высота"))):
            field = self._create_field(name)
            row, column = divmod(index, 2)
            position.addWidget(QLabel(label), row * 2, column)
            position.addWidget(field, row * 2 + 1, column)
        appearance = QVBoxLayout()
        layout.addLayout(appearance)
        self._font = QFontComboBox()
        self._font.setCurrentFont(QFont(self._settings.font_family))
        appearance.addWidget(QLabel("Шрифт"))
        appearance.addWidget(self._font)
        typography = QGridLayout()
        appearance.addLayout(typography)
        for column, (name, label) in enumerate((("font_size", "Размер шрифта"), ("line_spacing", "Между строками"))):
            typography.addWidget(QLabel(label), 0, column)
            typography.addWidget(self._create_field(name), 1, column)
        actions = QVBoxLayout()
        layout.addLayout(actions)
        self._show_live = QCheckBox("Предпросмотр текста поверх игры")
        actions.addWidget(self._show_live)
        save = QPushButton("Сохранить настройки текста")
        save.setObjectName("primaryButton")
        save.clicked.connect(self._save)
        actions.addWidget(save)
        self._message = QLabel("Оранжевый пунктир на кадре — область текста.\nX/Y задаются относительно экрана.")
        self._message.setObjectName("muted")
        self._message.setWordWrap(True)
        actions.addWidget(self._message)
        for field in self._fields.values():
            field.valueChanged.connect(self._changed)
        self._font.currentFontChanged.connect(self._changed)
        self._show_live.toggled.connect(self._toggle_live)
        self._preview.apply_settings(self._settings)

    def _create_field(self, name: str) -> QSpinBox:
        field = QSpinBox()
        field.setRange(*SETTING_LIMITS[name])
        field.setValue(getattr(self._settings, name))
        self._fields[name] = field
        return field

    @property
    def settings(self) -> OverlaySettings:
        return self._settings

    def _changed(self, *_args) -> None:
        self._settings = OverlaySettings(
            **{name: field.value() for name, field in self._fields.items()},
            font_family=self._font.currentFont().family(),
        )
        self._preview.apply_settings(self._settings)
        if self._live_preview is not None:
            self._live_preview.apply_settings(self._settings)
        self._message.setText("Изменения не сохранены")
        self.settings_changed.emit()

    def _save(self) -> None:
        try:
            save_settings(self._settings)
            self._message.setText("Сохранено")
        except OSError as error:
            QMessageBox.warning(self, "Не удалось сохранить оверлей", str(error))

    def _toggle_live(self, enabled: bool) -> None:
        self.close_preview()
        if enabled:
            self._live_preview = StatusOverlay(settings=self._settings)
            self._live_preview.hp_label.setText(self._preview.hp_label.text())
            self._live_preview.mana_label.setText(self._preview.mana_label.text())
            self._live_preview.bot_label.setText(self._preview.bot_label.text())
            self._live_preview.show()

    def update_values(self, hp: float, mana: float) -> None:
        self._preview.update_status(hp, mana)
        if self._live_preview is not None:
            self._live_preview.update_status(hp, mana)

    def close_preview(self) -> None:
        if self._live_preview is not None:
            self._live_preview.close()
            self._live_preview = None

    def region_in_game(self) -> tuple[int, int, int, int] | None:
        """Перевод экранных координат Qt в пиксели захвата с учётом DPI монитора."""
        hwnd = win32gui.FindWindow(None, GAME_WINDOW_NAME)
        settings = self._settings
        fallback = (settings.x, settings.y, settings.width, settings.height)
        if not hwnd:
            return fallback
        screen = QApplication.screenAt(QPoint(settings.x, settings.y)) or QApplication.primaryScreen()
        if screen is None:
            return fallback
        try:
            game_left, game_top = win32gui.ClientToScreen(hwnd, (0, 0))
            monitors = [win32api.GetMonitorInfo(handle) for handle, _, _ in win32api.EnumDisplayMonitors()]
            # Qt и Win32 могут по-разному экранировать имя DISPLAY1. На одном
            # мониторе имя вообще не нужно: его физические границы однозначны.
            def normalized(name: str) -> str:
                return name.replace("\\", "").replace(".", "").strip().casefold()
            matched = next((item for item in monitors if normalized(item["Device"]) == normalized(screen.name())), None)
            if matched is None and len(monitors) == 1:
                matched = monitors[0]
            if matched is None:
                matched = win32api.GetMonitorInfo(win32api.MonitorFromWindow(hwnd, 2))
            monitor = matched["Monitor"]
        except (OSError, StopIteration):
            return fallback
        scale = screen.devicePixelRatio()
        return (
            round(monitor[0] + (settings.x - screen.geometry().left()) * scale - game_left),
            round(monitor[1] + (settings.y - screen.geometry().top()) * scale - game_top),
            round(settings.width * scale), round(settings.height * scale),
        )
