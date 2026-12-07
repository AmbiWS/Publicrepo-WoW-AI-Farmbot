"""Настройка областей анализа и положения/оформления текста оверлея."""

import importlib

import numpy as np
from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import QApplication, QGroupBox, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from utils.DataAnalyzer import analyze_status, get_bar_percentage
from utils.WindowCapture import GameCapture
from features.playerStatus.StatusOverlay import StatusOverlay
from features.playerStatus.OverlaySettingsPanel import OverlaySettingsPanel
from . import MonsterHealthAnalyzer as health
from . import SkillRangeAnalyzer as skill
from . import FacingAnalyzer as facing
from .TargetAnalyzer import observe_target
from .CalibrationView import RegionView, preview_regions
from .CalibrationStyle import CALIBRATION_STYLE


class CalibrationWindow(QWidget):
    def __init__(self, source: GameCapture | None = None) -> None:
        super().__init__()
        self.setWindowTitle("WoW Vision — настройка областей")
        self.setObjectName("calibrationWindow")
        self.setStyleSheet(CALIBRATION_STYLE)
        self.resize(1380, 850)
        self._source = source if source is not None else GameCapture()
        self._started = False
        self._frame = None
        self.error: Exception | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        title = QLabel("Настройка интерфейса")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        hint = QLabel("Четыре области анализа и положение текста. В этом режиме бот не управляет игрой.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        content = QHBoxLayout()
        content.setSpacing(16)
        layout.addLayout(content, 1)
        frame_card = QGroupBox("Области на кадре игры")
        frame_layout = QVBoxLayout(frame_card)
        frame_layout.setContentsMargins(12, 22, 12, 12)
        legend = QHBoxLayout()
        for text, color in (("1  HP монстра", "#21994d"), ("2  Маркер цели", "#008eae"),
                            ("3  Цифра умения", "#bd3db1"), ("4  Текст", "#be730b"),
                            ("5  За спиной", "#7954b5")):
            item = QLabel(text)
            item.setStyleSheet(f"color: {color}; font-weight: 600;")
            legend.addWidget(item)
        frame_layout.addLayout(legend)
        self._view = RegionView()
        frame_layout.addWidget(self._view, 1)
        self._readings = QLabel("Ожидание кадра…")
        self._readings.setWordWrap(True)
        frame_layout.addWidget(self._readings)
        content.addWidget(frame_card, 1)
        sidebar = QVBoxLayout()
        content.addLayout(sidebar)
        text_card = QGroupBox("4   Текст оверлея")
        text_card.setObjectName("textSettings")
        text_card.setFixedWidth(340)
        text_layout = QVBoxLayout(text_card)
        text_layout.setContentsMargins(14, 24, 14, 14)
        preview_card = QGroupBox("Образец оформления")
        preview_card.setFixedWidth(340)
        preview_layout = QVBoxLayout(preview_card)
        self._status_panel = StatusOverlay(embedded=True)
        self._status_panel.bot_label.setText("Пример строки состояния бота")
        preview_layout.addWidget(self._status_panel)
        self._overlay_controls = OverlaySettingsPanel(self._status_panel)
        text_layout.addWidget(self._overlay_controls)
        self._overlay_controls.settings_changed.connect(self._update_text_region)
        sidebar.addWidget(text_card)
        sidebar.addWidget(preview_card)
        facing_card = QGroupBox("5   Цель за спиной")
        facing_card.setFixedWidth(340)
        facing_layout = QVBoxLayout(facing_card)
        facing_hint = QLabel("Задай FACING_ERROR_REGION в FacingAnalyzer.py и нажми R. "
                             "Когда видна именно ошибка направления, сохрани образец её текста.")
        facing_hint.setWordWrap(True)
        facing_layout.addWidget(facing_hint)
        sample_button = QPushButton("Сохранить образец ошибки")
        sample_button.clicked.connect(self._save_facing_template)
        facing_layout.addWidget(sample_button)
        sidebar.addWidget(facing_card)
        sidebar.addStretch()
        footer = QHBoxLayout()
        self._pixel = QLabel("Наведи курсор на кадр: здесь появятся исходные x, y и HSV.")
        self._pixel.setObjectName("muted")
        self._view.pixel_hovered.connect(self._show_pixel)
        footer.addWidget(self._pixel, 1)
        reload_button = QPushButton("Обновить области · R")
        reload_button.clicked.connect(self.reload_settings)
        footer.addWidget(reload_button)
        layout.addLayout(footer)

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self.refresh)
        for key in ("Q", "Escape"):
            QShortcut(QKeySequence(key), self).activated.connect(self.close)
        QShortcut(QKeySequence("R"), self).activated.connect(self.reload_settings)

    def start(self) -> None:
        self._source.start()
        self._started = True
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()
        self._overlay_controls.close_preview()
        if self._started:
            self._started = False
            self._source.stop()

    def refresh(self) -> None:
        try:
            if self._source.is_finished():
                self.close()
                return
            image = self._source.read_frame()
            if image is not None:
                self._update_text_region()
                self._frame = image
                self._view.set_frame(image)
                self._update_readings(image)
        except Exception as error:
            self.error = error
            self._timer.stop()
            self.close()

    def _update_readings(self, image: np.ndarray) -> None:
        player = analyze_status(image)
        self._overlay_controls.update_values(player.hp, player.mana)
        result = health.analyze_monster_health(image)
        # Для настройки самой цифры её цвет показываем независимо от наличия цели.
        number = skill.analyze_skill_range(image, target_present=True)
        target = observe_target(image)
        hp = "не настроено / вне кадра"
        if health.is_valid_region(image, health.MONSTER_HP_REGION):
            hp = f"{get_bar_percentage(image, health.MONSTER_HP_REGION, health.HP_COLOR_MIN, health.HP_COLOR_MAX):.1f}%"
        presence = {True: "есть", False: "нет", None: "не определена"}[result.target_present]
        digit = {True: "красная", False: "обычная", None: "не определена"}[number.out_of_range]
        status = f"{int(target.status)} — {target.status.description}" if target is not None else "не определён"
        behind = {True: "да", False: "нет", None: "нужны область и образец"}[facing.analyze_facing(image)]
        self._readings.setText(f"HP области: {hp} | Панель цели: {presence} | Цифра: {digit}\n"
                               f"Статус: {status} | Цель за спиной: {behind}")

    def _save_facing_template(self) -> None:
        try:
            if self._frame is None:
                raise ValueError("Дождись кадра игры с нужной надписью.")
            facing.save_template(self._frame)
            self._update_readings(self._frame)
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, "Образец ошибки", str(error))

    def _show_pixel(self, x: int, y: int, h: int, s: int, v: int) -> None:
        self._pixel.setText(f"Исходный кадр: x={x}, y={y}    HSV=({h}, {s}, {v})")

    def _update_text_region(self) -> None:
        self._view.text_region = self._overlay_controls.region_in_game()
        self._view.update()

    def reload_settings(self) -> None:
        try:
            importlib.invalidate_caches()
            importlib.reload(health)
            importlib.reload(skill)
            importlib.reload(facing)
            if self._frame is not None:
                self._update_readings(self._frame)
            self._view.update()
        except Exception as error:
            QMessageBox.warning(self, "Не удалось перечитать настройки", str(error))


def run_calibration(*, application: QApplication | None = None) -> int:
    app = application if application is not None else QApplication([])
    window = CalibrationWindow()
    try:
        window.start()
        window.show()
        result = app.exec()
        if window.error is not None:
            raise window.error
        return result
    finally:
        window.stop()
        window.close()
