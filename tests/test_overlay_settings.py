"""Сохранение оформления и применение позиции к игровому оверлею."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from features.playerStatus.OverlaySettings import OverlaySettings, load_settings, save_settings
from features.playerStatus import OverlaySettingsPanel as editor
from features.playerStatus.StatusOverlay import StatusOverlay


class OverlaySettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_settings_roundtrip_and_no_temporary_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "overlay.json"
            settings = OverlaySettings(x=800, y=150, font_family="Segoe UI", font_size=14, line_spacing=1)
            save_settings(settings, path)
            self.assertEqual(load_settings(path), settings)
            self.assertEqual(list(Path(directory).glob("*.tmp")), [])

    def test_invalid_settings_use_defaults(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "overlay.json"
            self.assertEqual(load_settings(path), OverlaySettings())
            for content in ('broken json', '{"width": -1}', '{"x": true}', '[]', '{"font_family": ""}'):
                path.write_text(content, encoding="utf-8")
                self.assertEqual(load_settings(path), OverlaySettings())

    def test_saved_position_and_style_apply_to_overlay(self):
        settings = OverlaySettings(x=300, y=200, width=500, height=120, font_size=14, line_spacing=1)
        overlay = StatusOverlay(settings=settings)
        self.addCleanup(overlay.close)
        self.assertEqual(overlay.geometry().getRect(), (300, 200, 500, 120))
        self.assertEqual(overlay.hp_label.font().pointSize(), 14)
        self.assertEqual(overlay.layout().spacing(), 1)

    def test_editor_updates_preview_and_saves_same_settings(self):
        preview = StatusOverlay(embedded=True)
        self.addCleanup(preview.close)
        panel = editor.OverlaySettingsPanel(preview)
        self.addCleanup(panel.close)
        panel._fields["x"].setValue(800)
        panel._fields["font_size"].setValue(16)
        self.assertEqual(preview.hp_label.font().pointSize(), 16)
        with patch.object(editor, "save_settings") as save:
            panel._save()
        save.assert_called_once_with(panel.settings)
        self.assertEqual(panel.settings.x, 800)

    def test_live_preview_is_closed_without_starting_capture(self):
        preview = StatusOverlay(embedded=True)
        self.addCleanup(preview.close)
        panel = editor.OverlaySettingsPanel(preview)
        self.addCleanup(panel.close)
        with patch.object(editor, "StatusOverlay") as overlay:
            panel._show_live.setChecked(True)
            overlay.return_value.show.assert_called_once()
            panel.close_preview()
            overlay.return_value.close.assert_called_once()

    def test_orange_region_accounts_for_game_origin_and_screen_dpi(self):
        preview = StatusOverlay(embedded=True)
        self.addCleanup(preview.close)
        panel = editor.OverlaySettingsPanel(preview)
        self.addCleanup(panel.close)
        panel._settings = OverlaySettings(x=100, y=100, width=400, height=100)
        screen = Mock()
        screen.name.return_value = "different-Qt-name"
        screen.devicePixelRatio.return_value = 1.5
        screen.geometry.return_value.left.return_value = 0
        screen.geometry.return_value.top.return_value = 0
        with patch.object(editor.win32gui, "FindWindow", return_value=1), patch.object(editor.win32gui, "ClientToScreen", return_value=(10, 30)), patch.object(editor.QApplication, "screenAt", return_value=screen), patch.object(editor.win32api, "EnumDisplayMonitors", return_value=[(1, None, None)]), patch.object(editor.win32api, "GetMonitorInfo", return_value={"Device": "test-monitor", "Monitor": (0, 0, 1920, 1080)}):
            self.assertEqual(panel.region_in_game(), (140, 120, 600, 150))

    def test_rectangle_is_available_even_without_game_window(self):
        preview = StatusOverlay(embedded=True)
        self.addCleanup(preview.close)
        panel = editor.OverlaySettingsPanel(preview)
        self.addCleanup(panel.close)
        panel._settings = OverlaySettings(x=100, y=100, width=400, height=100)
        with patch.object(editor.win32gui, "FindWindow", return_value=0):
            self.assertEqual(panel.region_in_game(), (100, 100, 400, 100))


if __name__ == "__main__":
    unittest.main()
