"""Qt-проверки без настоящих окон, игры и загрузки YOLO."""

import os
import threading
import unittest
from contextlib import ExitStack
from concurrent.futures import Future
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from features.mobFarm import EnemyOverlay as module
from features.mobFarm.EnemyDetector import Detection
from features.playerStatus.StatusOverlay import StatusOverlay, parse_args


class EnemyOverlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_paint_scales_boxes_and_keeps_background_transparent(self):
        overlay = module.EnemyOverlay("game")
        self.addCleanup(overlay.close)
        overlay.resize(640, 360)
        overlay.set_detections((Detection((100, 50, 200, 150), 0, "monster", 0.9),), (1280, 720))
        image = QImage(640, 360, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        overlay.render(painter)
        painter.end()
        self.assertEqual(image.pixelColor(50, 25), module.BOX_COLOR)
        self.assertEqual(image.pixelColor(75, 50).alpha(), 0)
        self.assertTrue(overlay.windowFlags() & Qt.WindowType.WindowTransparentForInput)
        overlay.clear_detections()
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        overlay.render(painter)
        painter.end()
        self.assertEqual(image.pixelColor(50, 25).alpha(), 0)

    def test_native_geometry_tracks_client_and_hides_when_unfocused(self):
        overlay = module.EnemyOverlay("game")
        self.addCleanup(overlay.close)
        with ExitStack() as stack:
            for name, value in (
                ("FindWindow", 1), ("IsWindowVisible", True), ("IsIconic", False),
                ("GetClientRect", (0, 0, 1280, 720)),
            ):
                stack.enter_context(patch.object(module.win32gui, name, return_value=value))
            origin = stack.enter_context(patch.object(module.win32gui, "ClientToScreen", return_value=(200, 100)))
            foreground = stack.enter_context(patch.object(module.win32gui, "GetForegroundWindow", return_value=1))
            position = stack.enter_context(patch.object(module.win32gui, "SetWindowPos"))
            stack.enter_context(patch.object(overlay, "show"))
            hide = stack.enter_context(patch.object(overlay, "hide"))
            stack.enter_context(patch.object(overlay, "winId", return_value=99))
            self.assertTrue(overlay.sync_to_game())
            self.assertEqual(position.call_args.args[2:6], (200, 100, 1280, 720))
            self.assertTrue(position.call_args.args[6] & module.win32con.SWP_NOACTIVATE)
            origin.return_value = (300, 150)
            self.assertTrue(overlay.sync_to_game())
            self.assertEqual(position.call_args.args[2:6], (300, 150, 1280, 720))
            foreground.return_value = 2
            self.assertFalse(overlay.sync_to_game())
            hide.assert_called_once()

    def test_worker_never_blocks_gui_or_queues_frames_and_expires_boxes(self):
        main_thread = threading.get_ident()
        worker_threads = []
        entered = threading.Event()
        release = threading.Event()
        detections = (Detection((10, 10, 20, 30), 0, "monster", 0.9),)

        class Detector:
            def __init__(self, *args, **kwargs):
                worker_threads.append(threading.get_ident())

            def detect(self, image):
                worker_threads.append(threading.get_ident())
                entered.set()
                release.wait(2)
                return detections

        overlay = Mock()
        overlay.sync_to_game.return_value = True
        image = np.zeros((100, 200, 3), np.uint8)
        with patch.object(module, "EnemyDetector", Detector), patch.object(module.time, "monotonic", return_value=100) as clock:
            controller = module.EnemyOverlayController(overlay, Path("fake.pt"))
            try:
                # Используем Event, а не время из подменённого module.time.
                for _ in range(100):
                    controller.refresh(image)
                    if entered.wait(0.005):
                        break
                self.assertTrue(entered.is_set())
                for _ in range(10):
                    controller.refresh(image)
                self.assertEqual(len(worker_threads), 2)
                self.assertNotEqual(worker_threads[0], main_thread)
                self.assertEqual(worker_threads[0], worker_threads[1])
                release.set()
                for _ in range(100):
                    controller.refresh(None)
                    if overlay.set_detections.called:
                        break
                    QTest.qWait(5)
                overlay.set_detections.assert_called_once_with(detections, (200, 100))
                self.assertEqual(controller.latest_result(), (detections, (200, 100), 100))
                overlay.clear_detections.reset_mock()
                clock.return_value = 101
                controller.refresh(None)
                overlay.clear_detections.assert_called_once()
                self.assertEqual(controller.latest_result()[0], ())
            finally:
                release.set()
                controller.close()

    def test_status_text_still_uses_500_ms_delay(self):
        overlay = StatusOverlay()
        self.addCleanup(overlay.close)
        overlay.update_status(10, 20)
        QTest.qWait(250)
        self.assertEqual(overlay.hp_label.text(), "HP: --%")
        overlay.update_status(30, 40)
        QTest.qWait(300)
        self.assertEqual(overlay.hp_label.text(), "HP: 30.0%")
        self.assertEqual(overlay.mana_label.text(), "MP: 40.0%")
        self.assertIsNone(parse_args([]).model)

    def test_paused_yolo_discards_in_flight_result_and_submits_nothing(self):
        overlay = Mock()
        overlay.sync_to_game.return_value = True
        loaded, prediction = Future(), Future()
        loaded.set_result(Mock())
        worker = Mock()
        worker.submit.side_effect = [loaded, prediction, Future()]
        image = np.zeros((100, 200, 3), np.uint8)
        with patch.object(module, "ThreadPoolExecutor", return_value=worker):
            controller = module.EnemyOverlayController(overlay, Path("fake.pt"))
            self.addCleanup(controller.close)
            controller.refresh(image)
            controller.set_paused(True)
            for _ in range(5):
                controller.refresh(image)
            self.assertEqual(worker.submit.call_count, 2)
            prediction.set_result((Detection((10, 10, 20, 30), 0, "monster", 0.9),))
            controller.refresh(image)
            overlay.set_detections.assert_not_called()
            self.assertEqual(controller.latest_result()[0], ())
            controller.set_paused(False)
            controller.refresh(image)
            self.assertEqual(worker.submit.call_count, 3)

    def test_rejects_stale_or_resized_results_and_propagates_worker_errors(self):
        image = np.zeros((100, 200, 3), np.uint8)
        detection = Detection((10, 10, 20, 30), 0, "monster", 0.9)
        for scenario in ("stale", "resized", "error"):
            with self.subTest(scenario=scenario):
                overlay = Mock()
                overlay.sync_to_game.return_value = True
                loaded = Future()
                loaded.set_result(Mock())
                prediction = Future()
                worker = Mock()
                worker.submit.side_effect = [loaded, prediction]
                with patch.object(module, "ThreadPoolExecutor", return_value=worker), patch.object(module.time, "monotonic", return_value=100) as clock:
                    controller = module.EnemyOverlayController(overlay, Path("fake.pt"))
                    try:
                        controller.refresh(image)
                        if scenario == "error":
                            prediction.set_exception(RuntimeError("inference failed"))
                            with self.assertRaisesRegex(RuntimeError, "inference failed"):
                                controller.refresh(None)
                        else:
                            if scenario == "stale":
                                clock.return_value = 101
                            else:
                                controller.refresh(np.zeros((200, 400, 3), np.uint8))
                            prediction.set_result((detection,))
                            controller.refresh(None)
                        overlay.set_detections.assert_not_called()
                        self.assertEqual(controller.latest_result()[0], ())
                    finally:
                        controller.close()
                    worker.shutdown.assert_called_once_with(wait=True, cancel_futures=True)

    def test_overlay_passes_ui_observation_and_yolo_result_to_bot(self):
        from features.playerStatus import StatusOverlay as status_module
        from features.mobFarm import BotController as bot_module
        from features.mobFarm import TargetAnalyzer, BotStatus

        frame = np.zeros((100, 200, 3), np.uint8)
        enemy = Detection((10, 10, 20, 30), 0, "snow_monster", 0.9)
        target = BotStatus.TargetObservation(BotStatus.TargetStatus.NO_TARGET, 100)
        app = Mock()
        timer = Mock()
        source = MagicMock()
        source.is_finished.return_value = False
        source.read_frame.return_value = frame
        with ExitStack() as stack:
            stack.enter_context(patch.object(status_module, "parse_args", return_value=Mock(model=Path("fake.pt"))))
            stack.enter_context(patch.object(status_module, "QTimer", return_value=timer))
            text_overlay = stack.enter_context(patch.object(status_module, "StatusOverlay"))
            stack.enter_context(patch("utils.WindowCapture.GameCapture", return_value=source))
            stack.enter_context(patch("utils.WindowsRuntime.stop_key_pressed", return_value=False))
            stack.enter_context(patch.object(BotStatus, "BotStatusFile"))
            observe = stack.enter_context(patch.object(TargetAnalyzer, "observe_target", return_value=target))
            bot = stack.enter_context(patch.object(bot_module, "BotController")).return_value
            bot.state = BotStatus.BotState(reason="waiting_for_monsters")
            controller = stack.enter_context(patch.object(module, "EnemyOverlayController")).return_value
            stack.enter_context(patch.object(module, "EnemyOverlay"))
            controller.latest_result.return_value = ((enemy,), (200, 100), 99.9)
            def event_loop():
                refresh = timer.timeout.connect.call_args.args[0]
                refresh()
                from utils.DataAnalyzer import PlayerStatus
                bot.update.assert_called_once_with(target, (enemy,), (200, 100), 99.9,
                                                   player_status=PlayerStatus(0, 0))
                observe.assert_called_once()
                source.read_frame.return_value = None
                refresh()
                bot.update.assert_called_once()  # Нет нового кадра — нет нового клика.
                return 0
            app.exec.side_effect = event_loop
            self.assertEqual(status_module.main([], application=app), 0)
            text_overlay.assert_called_once()
            text_overlay.return_value.show.assert_called_once()
            app.exit.assert_not_called()
            controller.close.assert_called_once()
            source.__exit__.assert_called_once()


if __name__ == "__main__":
    unittest.main()
