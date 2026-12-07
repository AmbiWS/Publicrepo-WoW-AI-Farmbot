"""Выход без нативных клавиатурных хуков и преждевременной выгрузки WGC."""

import unittest
from unittest.mock import Mock, patch

from utils import WindowsRuntime as module


class WindowsRuntimeTests(unittest.TestCase):
    def test_num9_checks_high_bit_without_hook(self):
        with patch.object(module.win32api, "GetAsyncKeyState", side_effect=(0, 1, 0x8000)) as state:
            self.assertFalse(module.stop_key_pressed())
            self.assertFalse(module.stop_key_pressed())
            self.assertTrue(module.stop_key_pressed())
            state.assert_called_with(module.win32con.VK_NUMPAD9)

    def test_capture_dll_is_pinned_once_and_temporary_reference_released(self):
        kernel = Mock()
        kernel.LoadLibraryExW.return_value = 123
        kernel.GetModuleHandleExW.return_value = True
        with patch.object(module, "_capture_library_pinned", False), patch.object(module.ctypes, "WinDLL", return_value=kernel):
            module.pin_capture_library()
            module.pin_capture_library()
        kernel.LoadLibraryExW.assert_called_once_with("GraphicsCapture.dll", None, 0x800)
        self.assertEqual(kernel.GetModuleHandleExW.call_args.args[:2], (1, "GraphicsCapture.dll"))
        kernel.FreeLibrary.assert_called_once_with(123)


if __name__ == "__main__":
    unittest.main()
