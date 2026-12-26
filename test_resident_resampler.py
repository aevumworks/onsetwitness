import shutil
import unittest

from replay_resident_resampler import replay, resident


class ResidentResamplerTests(unittest.TestCase):
    def test_bounded_complete_pcm(self):
        for raw,size in ((b"",2),(b"x",2),(b"\x00\x00",0)):
            with self.assertRaises(ValueError):
                resident(raw,size)

    @unittest.skipUnless(shutil.which("ffmpeg"),"requires FFmpeg")
    def test_native_single_process_preserves_state_under_split_writes(self):
        rows=replay()["rows"]
        self.assertEqual(len(rows),6)
        for row in rows:
            with self.subTest(row=row):
                self.assertTrue(row["same_pcm_as_continuous"])
                self.assertFalse(row["reset_pcm_exact"])
                self.assertGreater(row["submitted_blocks"],1)
                if row["requested_bytes_per_write"]%2:
                    self.assertGreater(row["odd_internal_cut_count"],0)
        self.assertEqual(len({r["sha256"] for r in rows[:3]}),1)
        self.assertEqual(len({r["sha256"] for r in rows[3:]}),1)
        self.assertEqual({r["output_samples"] for r in rows[:3]},{32000})
        self.assertEqual({r["output_samples"] for r in rows[3:]},{21791})
