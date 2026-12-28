import unittest
from replay_browser_voice import samples
class BrowserVoiceOracleTests(unittest.TestCase):
    def test_frame_coverage_not_just_count(self):
        self.assertEqual(samples([[0,2,.25],[2,4,0]],4),[.25,.25,0,0])
        for bad in ([[0,1,.25],[2,4,0]],[[0,3,0],[2,4,0]],[[0,3,0]],[[0,5,0]]):
            with self.assertRaises(ValueError):samples(bad,4)
