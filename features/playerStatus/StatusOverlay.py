"""Панель значений HP/MP и запуск игрового оверлея с рамками монстров."""

import argparse
import sys
import time
from contextlib import ExitStack
from pathlib import Path

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

if __package__:
    from .OverlaySettings import OverlaySettings, load_settings
else:
    from OverlaySettings import OverlaySettings, load_settings
TEXT_UPDATE_INTERVAL_MS = 500
FRAME_POLL_INTERVAL_MS = 33


class StatusOverlay(QWidget):
    """Показывает последние значения с ограничением частоты обновления текста.

    Создание виджета и вызовы update_status() выполняются в GUI-потоке.
    """

    def __init__(self, *, embedded: bool = False, settings: OverlaySettings | None = None) -> None:
        super().__init__()
        self._embedded = embedded
        settings = settings if settings is not None else load_settings()
        if not embedded:
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.Tool
                | Qt.WindowType.WindowTransparentForInput
                | Qt.WindowType.WindowDoesNotAcceptFocus
            )
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        else:
            self.setObjectName("statusPreview")
            self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            self.setStyleSheet(
                "QWidget#statusPreview { background: #172332; border-radius: 10px; }"
                "QWidget#statusPreview QLabel { background: transparent; border: none; }"
            )

        layout = QVBoxLayout(self)
        margins = (12, 10, 12, 10) if embedded else (0, 0, 0, 0)
        layout.setContentsMargins(*margins)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        font = QFont(settings.font_family, settings.font_size, QFont.Weight.Bold)
        self.hp_label = self._create_label("HP", "lime", font)
        self.mana_label = self._create_label("MP", "cyan", font)
        layout.addWidget(self.hp_label)
        layout.addWidget(self.mana_label)
        self.bot_label = QLabel("Бот: ожидание анализа", self)
        self.bot_label.setWordWrap(embedded)
        self.bot_label.setFont(font)
        self.bot_label.setStyleSheet("color: white;")
        layout.addWidget(self.bot_label)
        self.apply_settings(settings)

        self._pending_status: tuple[float, float] | None = None
        self._text_timer = QTimer(self)
        self._text_timer.setSingleShot(True)
        self._text_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._text_timer.setInterval(TEXT_UPDATE_INTERVAL_MS)
        self._text_timer.timeout.connect(self._apply_pending_status)

    def apply_settings(self, settings: OverlaySettings) -> None:
        """Один и тот же метод применяется к предпросмотру и игровому оверлею."""
        if not self._embedded:
            self.setGeometry(settings.x, settings.y, settings.width, settings.height)
        self.layout().setSpacing(settings.line_spacing)
        font = QFont(settings.font_family, settings.font_size, QFont.Weight.Bold)
        for label in (self.hp_label, self.mana_label, self.bot_label):
            label.setFont(font)

    def _create_label(self, title: str, color: str, font: QFont) -> QLabel:
        label = QLabel(f"{title}: --%", self)
        label.setFont(font)
        label.setStyleSheet(f"color: {color};")
        return label

    def update_status(self, hp: float, mana: float) -> None:
        self._pending_status = (hp, mana)
        # Не перезапускаем таймер каждым кадром: поток кадров непрерывен.
        if not self._text_timer.isActive():
            self._text_timer.start()

    def _apply_pending_status(self) -> None:
        if self._pending_status is None:
            return
        hp, mana = self._pending_status
        self._pending_status = None
        self.hp_label.setText(f"HP: {hp:.1f}%")
        self.mana_label.setText(f"MP: {mana:.1f}%")

    def update_bot_state(self, state) -> None:
        """Показывает причину ожидания, чтобы рамки YOLO не путать с готовностью к клику."""
        messages = {
            "target_observation_unavailable": "статус цели не определён",
            "target_observed": "цель уже выбрана",
            "detections_stale": "результат YOLO старше 150 мс",
            "waiting_for_monsters": "ожидание монстров",
            "no_eligible_monsters": "нет подходящего монстра с уверенностью 80%",
            "click_sent_awaiting_target_confirmation": "клик отправлен, проверяем цель",
            "click_rejected_by_game_window_checks": "клик отклонён: окно или положение курсора",
            "aiming": "наведение камеры (ПКМ)",
            "approaching": "движение к цели (W)",
            "approach_timeout": "бег дольше 3 секунд; сбрасываем цель и выбираем заново",
            "search_turning": "нет монстров 5 секунд; разворот камеры ≈180°",
            "facing_confirming": "проверяем ошибку: цель за спиной",
            "facing_turning": "цель за спиной; один разворот ≈180°",
            "facing_turn_finished": "разворот к цели завершён; продолжаем бой",
            "facing_input_unavailable": "разворот к цели отклонён проверкой окна",
            "search_waiting_for_frame": "поиск: ждём свежий результат YOLO",
            "search_input_unavailable": "разворот отклонён проверкой окна игры",
            "ready_to_attack": "в радиусе умения, W отпущена",
            "skill_range_unknown": "цвет цифры не определён, движение остановлено",
            "selected_target_not_tracked": "нужен монстр, выбранный ботом",
            "navigation_input_rejected": "управление отклонено проверкой окна",
            "target_loss_unconfirmed": "цель зафиксирована; проверяем исчезновение панели",
            "left_click_locked_until_death": "таргет зафиксирован; ЛКМ отключена",
            "camera_anchor_unavailable": "нет свободного места для начала поворота ПКМ",
            "camera_turn_interrupted": "поворот прерван, повторная ПКМ заблокирована",
            "awaiting_target_confirmation": "ждём таргет; повтор ЛКМ не чаще раза в секунду",
            "pending_monster_not_found": "ждём рамку прежнего монстра, других не кликаем",
            "attacking": "атака · 3 каждые 200–400 мс",
            "confirming_target_death": "проверяем смерть цели",
            "clearing_dead_target": "цель мертва; сбрасываем таргет",
            "combat_input_unavailable": "нажатие умения отклонено проверкой окна",
            "holding_position": "атака начата; W отпущена, ждём дальность умения",
            "recovering": "восстановление HP/MP · 0, ожидание 10 секунд",
            "recovery_preparing": "пауза 1 секунда перед восстановлением · 0",
            "player_status_unavailable": "ждём значения HP/MP перед новой целью",
            "recovery_input_unavailable": "восстановление: нажатие 0 отклонено проверкой окна",
        }
        self.bot_label.setText(f"Бот [{int(state.stage)}]: " + messages.get(state.reason, state.reason))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, help="Добавить рамки YOLO из локальной .pt модели")
    parser.add_argument("--device", default=None, help="0 — NVIDIA GPU; cpu — процессор")
    parser.add_argument("--confidence", type=float, default=0.5)
    parser.add_argument("--image-size", type=int, default=960)
    args = parser.parse_args(argv)
    if args.model is not None:
        args.model = args.model.resolve()
        if not args.model.is_file() or args.model.suffix.lower() != ".pt":
            parser.error(f"Не найдена локальная .pt модель: {args.model}")
    if not 0 < args.confidence <= 1 or args.image_size <= 0:
        parser.error("confidence должен быть в (0, 1], image-size — положительным")
    return args


def main(argv: list[str] | None = None, *, application: QApplication | None = None) -> int:
    args = parse_args(argv)
    # Для прямого запуска файла добавляем корень проекта только в точке входа.
    if not __package__:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

    from utils.DataAnalyzer import analyze_status
    from utils.WindowCapture import GAME_WINDOW_NAME, GameCapture
    from utils.WindowsRuntime import stop_key_pressed
    from features.mobFarm.BotStatus import BotStatusFile
    from features.mobFarm.BotController import BotController
    from features.mobFarm.NavigationController import NavigationController
    from features.mobFarm.CombatController import CombatController
    from features.mobFarm.RecoveryController import RecoveryController
    from features.mobFarm.SearchController import SearchController
    from features.mobFarm.FacingController import FacingController
    from features.mobFarm.TargetAnalyzer import observe_target

    app = application if application is not None else QApplication(sys.argv)
    overlay = StatusOverlay()
    source = GameCapture()
    timer = QTimer(app)
    enemy_controller = None
    bot = BotController(BotStatusFile(), navigation=NavigationController(),
                        combat=CombatController(), recovery=RecoveryController(),
                        search=SearchController(), facing=FacingController())

    def refresh_status() -> None:
        try:
            if stop_key_pressed():
                source.request_stop()
            if source.is_finished():
                timer.stop()
                bot.close()
                app.quit()
                return
            image = source.read_frame()
            captured_at = time.monotonic()
            if enemy_controller is not None:
                enemy_controller.set_paused(bot.target_active)
                enemy_controller.refresh(image)
            if image is not None:
                status = analyze_status(image)
                overlay.update_status(status.hp, status.mana)
                target = observe_target(image, captured_at=captured_at)
                # Без нового наблюдения интерфейса повторные клики не выполняем.
                detections, frame_size, detected_at = (
                    enemy_controller.latest_result() if enemy_controller is not None
                    else ((), (image.shape[1], image.shape[0]), 0.0)
                )
                bot.update(target, detections, frame_size, detected_at, player_status=status)
                overlay.update_bot_state(bot.state)
            else:
                bot.idle()
        except Exception:
            bot.close()
            # Qt-слот сообщает об ошибке и завершает приложение с очисткой ресурсов.
            sys.excepthook(*sys.exc_info())
            app.exit(1)

    timer.timeout.connect(refresh_status)

    with ExitStack() as resources:
        resources.callback(overlay.close)
        # Рамки скрываются при Alt+Tab; отсутствие видимых окон не останавливает бота.
        quit_on_last_window = app.quitOnLastWindowClosed()
        app.setQuitOnLastWindowClosed(False)
        resources.callback(app.setQuitOnLastWindowClosed, quit_on_last_window)
        if args.model is not None:
            from features.mobFarm.EnemyOverlay import EnemyOverlay, EnemyOverlayController

            enemy_overlay = EnemyOverlay(GAME_WINDOW_NAME)
            resources.callback(enemy_overlay.close)
            enemy_controller = EnemyOverlayController(
                enemy_overlay,
                args.model,
                confidence=args.confidence,
                image_size=args.image_size,
                device=args.device,
            )
            resources.callback(enemy_controller.close)
        resources.enter_context(source)
        resources.callback(timer.stop)
        resources.callback(bot.close)

        overlay.show()
        timer.start(FRAME_POLL_INTERVAL_MS)
        return app.exec()


if __name__ == "__main__":
    sys.exit(main())
