import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
import yaml

from scripts.train_enemy_detector import prepare_dataset, validate_samples


class TrainingDatasetTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.source = self.root / "raw"
        self.source.mkdir()
        for index in range(5):
            self.add_sample(self.source, f"image_{index}")

    def add_sample(self, folder, name):
        folder.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(folder / f"{name}.jpg"), np.zeros((40, 80, 3), np.uint8))
        (folder / f"{name}.txt").write_text("0 0.5 0.5 0.2 0.4\n", encoding="utf-8")

    def test_snapshot_preserves_sources_and_has_disjoint_splits(self):
        before = {path.name: path.read_bytes() for path in self.source.iterdir()}
        destination = self.root / "snapshot"
        config = prepare_dataset(self.source, destination)
        metadata = yaml.safe_load(config.read_text(encoding="utf-8"))
        self.assertEqual(metadata["names"], {0: "snow_monster"})
        training = {path.name for path in (destination / "images/train").iterdir()}
        validation = {path.name for path in (destination / "images/val").iterdir()}
        self.assertEqual((len(training), len(validation)), (4, 1))
        self.assertFalse(training & validation)
        self.assertEqual(before, {path.name: path.read_bytes() for path in self.source.iterdir()})
        with self.assertRaises(FileExistsError):
            prepare_dataset(self.source, destination)

    def test_separate_session_is_held_out(self):
        for index in range(2):
            self.add_sample(self.source / "session_02", f"other_{index}")
        destination = self.root / "snapshot"
        prepare_dataset(self.source, destination)
        validation = {path.name for path in (destination / "images/val").iterdir()}
        self.assertEqual(validation, {"other_0.jpg", "other_1.jpg"})

    def test_invalid_labels_fail_before_copying(self):
        for text in ("1 0.5 0.5 0.2 0.4", "0 nan 0.5 0.2 0.4", "0 0.1 0.5 0.9 0.4", "0 0.5 0.5"):
            with self.subTest(text=text):
                (self.source / "image_0.txt").write_text(text)
                with self.assertRaises(ValueError):
                    prepare_dataset(self.source, self.root / "invalid")
                self.assertFalse((self.root / "invalid").exists())

    def test_missing_label_and_orphan_label(self):
        (self.source / "orphan.txt").write_text("")
        with self.assertRaises(ValueError):
            validate_samples(self.source)
        (self.source / "orphan.txt").unlink()
        (self.source / "image_0.txt").unlink()
        with self.assertRaises(ValueError):
            validate_samples(self.source)

    def test_explicit_holdout_keeps_new_samples_in_training(self):
        session = self.source / "session_02"
        self.add_sample(session, "new_positive")
        self.add_sample(session, "background_train")
        self.add_sample(session, "background_val")
        for name in ("background_train", "background_val"):
            (session / f"{name}.txt").write_text("")
        manifest = self.root / "validation.txt"
        manifest.write_text("image_4.jpg\nsession_02/background_val.jpg\n")
        destination = self.root / "snapshot"
        prepare_dataset(self.source, destination, validation_list=manifest)
        training = {path.name for path in (destination / "images/train").iterdir()}
        validation = {path.name for path in (destination / "images/val").iterdir()}
        self.assertIn("new_positive.jpg", training)
        self.assertIn("background_train.jpg", training)
        self.assertEqual(validation, {"image_4.jpg", "background_val.jpg"})
        self.assertFalse(training & validation)

    def test_invalid_explicit_holdout_does_not_create_dataset(self):
        manifest = self.root / "validation.txt"
        destination = self.root / "snapshot"
        for text in ("", "missing.jpg", "\n".join(f"image_{index}.jpg" for index in range(5))):
            with self.subTest(text=text):
                manifest.write_text(text)
                with self.assertRaises(ValueError):
                    prepare_dataset(self.source, destination, validation_list=manifest)
                self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
