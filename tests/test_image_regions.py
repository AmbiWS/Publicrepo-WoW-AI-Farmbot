"""Некорректная область не должна превращаться в исключение OpenCV."""

import unittest

import numpy as np

from utils.DataAnalyzer import analyze_status, get_bar_percentage
from utils.ImageRegions import is_valid_region


class ImageRegionTests(unittest.TestCase):
    def test_region_must_fit_entire_bgr_frame(self):
        image = np.zeros((10, 20, 3), np.uint8)
        self.assertTrue(is_valid_region(image, (19, 9, 1, 1)))
        for region in (None, (-1, 0, 1, 1), (0, 0, 0, 1), (0, 0, 1, -1), (19, 9, 2, 1)):
            with self.subTest(region=region):
                self.assertFalse(is_valid_region(image, region))

    def test_invalid_channel_count_and_empty_frames_do_not_reach_opencv(self):
        for shape in ((10, 20), (10, 20, 4), (0, 20, 3), (10, 0, 3), (0,)):
            with self.subTest(shape=shape):
                image = np.zeros(shape, np.uint8)
                self.assertFalse(is_valid_region(image, (0, 0, 1, 1)))
                self.assertEqual(get_bar_percentage(image, (0, 0, 1, 1), (0, 0, 0), (179, 255, 255)), 0)
                self.assertEqual(analyze_status(image), (0, 0))


if __name__ == "__main__":
    unittest.main()
