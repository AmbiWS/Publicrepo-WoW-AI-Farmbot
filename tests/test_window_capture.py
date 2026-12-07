"""Проверки обрезки без запуска игры и нативного потока захвата."""

import unittest
from contextlib import ExitStack
from unittest.mock import Mock, patch

import numpy as np

from utils import WindowCapture as module


class ClientCropTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(module.win32gui, "FindWindow", return_value=1))
        stack.enter_context(patch.object(module.win32gui, "GetWindowRect", return_value=(-8, -8, 1928, 1048)))
        stack.enter_context(patch.object(module.win32gui, "ClientToScreen", return_value=(0, 23)))
        stack.enter_context(patch.object(module.win32gui, "GetClientRect", return_value=(0, 0, 1920, 1017)))
        self.bounds = stack.enter_context(patch.object(module, "visible_window_bounds", return_value=(0, 0, 1920, 1040)))

    def test_wgc_visible_frame_preserves_entire_client(self):
        image = np.zeros((1040, 1920, 3), np.uint8)
        image[23, 0] = (10, 20, 30)
        cropped = module.crop_to_client_area(image)
        self.assertEqual(cropped.shape, (1017, 1920, 3))
        np.testing.assert_array_equal(cropped[0, 0], (10, 20, 30))
        self.assertTrue(np.shares_memory(image, cropped))

    def test_full_window_frame_includes_invisible_borders(self):
        image = np.zeros((1056, 1936, 3), np.uint8)
        image[31, 8] = (10, 20, 30)
        cropped = module.crop_to_client_area(image)
        self.assertEqual(cropped.shape, (1017, 1920, 3))
        np.testing.assert_array_equal(cropped[0, 0], (10, 20, 30))

    def test_client_frame_is_not_cropped_again(self):
        image = np.zeros((1017, 1920, 3), np.uint8)
        self.assertIs(module.crop_to_client_area(image), image)
        self.bounds.assert_not_called()

    def test_unavailable_dwm_bounds_use_window_rect(self):
        self.bounds.return_value = None
        image = np.zeros((1056, 1936, 3), np.uint8)
        self.assertEqual(module.crop_to_client_area(image).shape, (1017, 1920, 3))


class CaptureShutdownTests(unittest.TestCase):
    def test_stop_is_owned_by_caller_and_is_idempotent(self):
        source = module.GameCapture()
        control = Mock()
        control.is_finished.return_value = False
        source._control = control
        source.request_stop()
        callback_control = Mock()
        source.on_frame_arrived(Mock(), callback_control)
        callback_control.stop.assert_not_called()
        source.stop()
        source.stop()
        control.stop.assert_called_once()

    def test_finished_capture_is_joined_without_second_stop(self):
        source = module.GameCapture()
        control = Mock()
        control.is_finished.return_value = True
        source._control = control
        source.stop()
        control.wait.assert_called_once()
        control.stop.assert_not_called()


if __name__ == "__main__":
    unittest.main()
