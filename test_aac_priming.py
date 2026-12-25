import shutil
import subprocess
import unittest
from replay_aac_priming import replay


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "optional FFmpeg and ffprobe")
class AacPrimingReplayTests(unittest.TestCase):
    def test_actual_7_1_6_stream_copy(self):
        version = subprocess.check_output(["ffmpeg", "-version"], text=True).splitlines()[0]
        if not version.startswith("ffmpeg version 7.1.6"):
            self.skipTest("observed regression pinned to FFmpeg 7.1.6")
        result = replay()
        self.assertTrue(result["m4a_packet_payloads_identical"])
        self.assertTrue(result["pcm_identical_after_original_skip"])
        self.assertTrue(result["adts_and_roundtrip_pcm_identical"])
        self.assertEqual(result["streams"]["original.m4a"], {
            "packets": 9, "first_packet_skip_samples": 1024,
            "decoded_samples": 8192, "peak_sample": 2048})
        for name in ("transport.aac", "roundtrip.m4a"):
            self.assertEqual(result["streams"][name], {
                "packets": 9, "first_packet_skip_samples": 0,
                "decoded_samples": 9216, "peak_sample": 3072})
