"""Проверки адаптера YOLO без скачивания весов, GPU и открытия окон."""

import sys
import tempfile
import threading
import time
import types
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

from features.mobFarm import EnemyDetector as module


class EnemyDetectorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.model_path = Path(self.directory.name) / "test.pt"
        self.model_path.touch()
        self.image = np.zeros((740, 1280, 3), dtype=np.uint8)

        self.boxes = types.SimpleNamespace(
            xyxy=np.array([[100, 80, 200, 300]]),
            cls=np.array([2]),
            conf=np.array([0.85]),
        )
        tensor_boxes = Mock()
        tensor_boxes.cpu.return_value.numpy.return_value = self.boxes
        self.model = Mock(task="detect")
        self.model.predict.return_value = [
            types.SimpleNamespace(boxes=tensor_boxes, names={2: "monster"})
        ]
        self.factory = Mock(return_value=self.model)
        fake = types.ModuleType("ultralytics")
        fake.YOLO = self.factory
        self.modules = patch.dict(sys.modules, {"ultralytics": fake})
        self.modules.start()
        self.addCleanup(self.modules.stop)

    def test_full_frame_and_original_coordinates(self) -> None:
        detector = module.EnemyDetector(self.model_path, device="0", classes=[2])
        original = self.image.copy()
        detections = detector.detect(self.image)
        self.assertEqual(detections, (module.Detection((100, 80, 200, 300), 2, "monster", 0.85),))
        arguments = self.model.predict.call_args.kwargs
        self.assertIs(arguments["source"], self.image)
        self.assertEqual(arguments["classes"], [2])
        self.assertEqual(arguments["device"], "0")
        preview = module.draw_detections(self.image, detections)
        np.testing.assert_array_equal(self.image, original)
        self.assertFalse(np.array_equal(preview, original))

    def test_empty_detections(self) -> None:
        self.boxes.xyxy = np.empty((0, 4))
        self.boxes.cls = self.boxes.conf = np.empty(0)
        detector = module.EnemyDetector(self.model_path)
        self.assertEqual(detector.detect(self.image), ())
        self.model.predict.return_value[0].boxes = None
        self.assertEqual(detector.detect(self.image), ())

    def test_invalid_configuration(self) -> None:
        for options in ({"confidence": 0}, {"confidence": 1.1}, {"image_size": 0}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                module.EnemyDetector(self.model_path, **options)
        self.factory.assert_not_called()
        with self.assertRaises(FileNotFoundError):
            module.main(["--model", str(self.model_path.parent / "missing.pt")])
        self.model.task = "classify"
        with self.assertRaises(ValueError):
            module.EnemyDetector(self.model_path)

    def test_missing_dependency_has_clear_error(self) -> None:
        with patch.dict(sys.modules, {"ultralytics": None}):
            with self.assertRaisesRegex(RuntimeError, "YOLO.md"):
                module.EnemyDetector(self.model_path)

    def test_worker_thread_and_cleanup(self) -> None:
        from utils import WindowCapture

        main_thread = threading.get_ident()
        worker_threads = []
        def load(*args):
            worker_threads.append(threading.get_ident())
            return self.model
        def predict(**kwargs):
            worker_threads.append(threading.get_ident())
            time.sleep(0.01)
            return [types.SimpleNamespace(boxes=None)]
        self.factory.side_effect = load
        self.model.predict.side_effect = predict
        source = Mock()
        source.__enter__ = Mock(return_value=source)
        source.__exit__ = Mock(return_value=False)
        source.is_finished.return_value = False
        source.read_frame.return_value = self.image
        frames = []
        deadline = time.monotonic() + 3
        def show(name, frame):
            self.assertEqual(threading.get_ident(), main_thread)
            frames.append(frame)
        def pump(delay):
            time.sleep(0.005)
            if len(frames) > 1 or time.monotonic() > deadline:
                source.is_finished.return_value = True
            return -1

        with ExitStack() as stack:
            stack.enter_context(patch.object(WindowCapture, "GameCapture", return_value=source))
            stack.enter_context(patch("utils.WindowsRuntime.stop_key_pressed", return_value=False))
            for name in ("namedWindow", "resizeWindow"):
                stack.enter_context(patch.object(module.cv2, name))
            destroy = stack.enter_context(patch.object(module.cv2, "destroyAllWindows"))
            stack.enter_context(patch.object(module.cv2, "imshow", side_effect=show))
            stack.enter_context(patch.object(module.cv2, "waitKey", side_effect=pump))
            stack.enter_context(patch.object(module.cv2, "getWindowProperty", return_value=1))
            self.assertEqual(module.main(["--model", str(self.model_path)]), 0)
            self.assertGreater(len(frames), 1)
            self.assertEqual(len(set(worker_threads)), 1)
            self.assertNotEqual(worker_threads[0], main_thread)
            source.__exit__.assert_called_once()
            destroy.assert_called_once()


if __name__ == "__main__":
    unittest.main()
