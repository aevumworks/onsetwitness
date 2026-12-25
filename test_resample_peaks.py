import shutil
import unittest
from replay_resample_peaks import replay


@unittest.skipUnless(shutil.which('ffmpeg'),'requires FFmpeg')
class ResamplePeakTests(unittest.TestCase):
    def test_native_float_resampling_and_integer_rail_control(self):
        r=replay();low,high=r['13000'],r['26214']
        for row in (low,high):
            self.assertLess(row['source_peak'],1)
            self.assertEqual(row['source_samples_at_rails'],0)
            self.assertEqual(row['source_samples'],48000)
            self.assertEqual(row['oversampled_count'],192000)
            self.assertTrue(row['input_unchanged'])
        self.assertLess(low['oversampled_float_peak'],1)
        self.assertEqual(low['float_above_one'],0)
        self.assertEqual(low['integer_at_rails'],0)
        self.assertGreater(high['interior_float_peak'],1)
        self.assertGreater(high['float_above_one'],0)
        self.assertEqual(high['float_above_one'],high['integer_at_rails'])
        self.assertEqual(high['above_one_not_at_rail'],0)
