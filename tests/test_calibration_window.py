"""Координаты настройки, разделение preview/анализа и общий запуск."""

import os
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtWidgets import QApplication

import main as launcher
from features.mobFarm import CalibrationWindow as module
from features.mobFarm import MonsterHealthAnalyzer as health
from features.mobFarm import SkillRangeAnalyzer as skill
from features.mobFarm import FacingAnalyzer as facing
from features.mobFarm.TargetAnalyzer import observe_target


class CalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_pixel_coordinates_ignore_resize_and_letterboxing(self):
        view = module.RegionView()
        self.addCleanup(view.close)
        image = np.zeros((100, 200, 3), np.uint8)
        image[50, 100] = (0, 255, 0)
        view.set_frame(image)
        for size in ((1000, 600), (800, 800)):
            with self.subTest(size=size):
                view.resize(*size)
                self.assertEqual(view.sample_pixel(view.image_rect().center()), (100, 50, 60, 255, 255))
                self.assertIsNone(view.sample_pixel(QPointF(0, 0)))
        np.testing.assert_array_equal(image[50, 100], [0, 255, 0])

    def test_preview_examples_do_not_activate_analysis(self):
        with patch.object(health, "MONSTER_HP_REGION", None), patch.object(health, "TARGET_MARKER_REGION", None), patch.object(skill, "SKILL_NUMBER_REGION", None), patch.object(facing, "FACING_ERROR_REGION", None):
            items = module.preview_regions()
            self.assertEqual(len(items), 4)
            self.assertTrue(all(not item.configured for item in items))
            self.assertIsNone(observe_target(np.zeros((1017, 1920, 3), np.uint8)))

    def test_configured_rectangle_is_painted_and_input_is_unchanged(self):
        image = np.zeros((100, 200, 3), np.uint8)
        view = module.RegionView()
        self.addCleanup(view.close)
        view.resize(800, 400)
        view.set_frame(image)
        target = QImage(800, 400, QImage.Format.Format_ARGB32)
        target.fill(0)
        with patch.object(health, "MONSTER_HP_REGION", (10, 20, 50, 10)):
            painter = QPainter(target)
            view.render(painter)
            painter.end()
        self.assertEqual(target.pixelColor(40, 80).name(), "#00ff00")
        self.assertFalse(image.any())

    def test_capture_is_cleaned_up_after_calibration(self):
        source = Mock()
        source.is_finished.return_value = False
        source.read_frame.return_value = np.zeros((1017, 1920, 3), np.uint8)
        app = Mock()
        with patch.object(module, "GameCapture", return_value=source):
            app.exec.return_value = 0
            self.assertEqual(module.run_calibration(application=app), 0)
        source.start.assert_called_once()
        source.stop.assert_called_once()

    def test_fourth_text_region_is_painted_without_modifying_frame(self):
        image = np.zeros((100, 200, 3), np.uint8)
        view = module.RegionView()
        self.addCleanup(view.close)
        view.resize(800, 400)
        view.set_frame(image)
        view.text_region = (10, 20, 50, 10)
        target = QImage(800, 400, QImage.Format.Format_ARGB32)
        target.fill(0)
        painter = QPainter(target)
        view.render(painter)
        painter.end()
        self.assertEqual(target.pixelColor(40, 80).name(), "#ffa500")
        self.assertFalse(image.any())

    def test_player_status_text_is_embedded_in_setup_window(self):
        window = module.CalibrationWindow(source=Mock())
        self.addCleanup(window.close)
        image = np.zeros((100, 200, 3), np.uint8)
        with patch.object(module, "analyze_status", return_value=Mock(hp=75.0, mana=40.0)):
            window._update_readings(image)
        panel = window._status_panel
        panel._apply_pending_status()
        self.assertEqual(panel.hp_label.text(), "HP: 75.0%")
        self.assertEqual(panel.mana_label.text(), "MP: 40.0%")
        self.assertIs(panel.window(), window)
        self.assertFalse(panel.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)

    def test_reload_updates_module_settings_and_readings(self):
        window = module.CalibrationWindow(source=Mock())
        self.addCleanup(window.close)
        window._frame = np.zeros((100, 200, 3), np.uint8)
        with patch.object(module.importlib, "reload") as reload_module, patch.object(window, "_update_readings") as readings:
            window.reload_settings()
            self.assertEqual([call.args[0] for call in reload_module.call_args_list], [health, skill, facing])
            readings.assert_called_once_with(window._frame)


class LauncherTests(unittest.TestCase):
    def test_setup_does_not_start_overlay_or_yolo(self):
        app = Mock()
        with patch.object(module, "run_calibration", return_value=0) as setup, patch("features.playerStatus.StatusOverlay.main") as overlay:
            self.assertEqual(launcher.run_mode("setup", app), 0)
            setup.assert_called_once_with(application=app)
            overlay.assert_not_called()

    def test_overlay_gets_existing_qt_app_and_absolute_model(self):
        app = Mock()
        with patch("features.playerStatus.StatusOverlay.main", return_value=0) as overlay:
            self.assertEqual(launcher.run_mode("overlay", app), 0)
            arguments = overlay.call_args.args[0]
            self.assertTrue(Path(arguments[1]).is_absolute())
            self.assertEqual(Path(arguments[1]).name, "wow-enemies-v3.pt")
            self.assertIs(overlay.call_args.kwargs["application"], app)

    def test_bootstrap_selects_project_environment_from_other_interpreter(self):
        with patch.object(launcher.sys, "executable", str(launcher.PROJECT_ROOT / ".venv/Scripts/python.exe")), patch.object(launcher.subprocess, "run") as child:
            child.return_value.returncode = 0
            self.assertEqual(launcher.main(), 0)
            self.assertEqual(child.call_args.args[0], [str(launcher.PROJECT_PYTHON), str(launcher.PROJECT_ROOT / "main.py")])
            self.assertEqual(child.call_args.kwargs["cwd"], launcher.PROJECT_ROOT)


if __name__ == "__main__":
    unittest.main()
