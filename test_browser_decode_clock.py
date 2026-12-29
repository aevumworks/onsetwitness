import unittest
from replay_browser_decode_clock import reconcile
class ClockTests(unittest.TestCase):
    def rows(self):
        return [dict(source_rate=24000,rate=r,source_frames_per_clip=n,
                     whole_frames=4*n*r//24000,part_frames=[n*r//24000]*4,
                     actual_rates=[r]*5)
                for r in (24000,44100,48000) for n in (2400,2401)]
    def test_fractional_model(self):
        x=reconcile(self.rows())
        self.assertEqual([v["whole_minus_joined"] for v in x],[0,0,0,3,0,0])
        self.assertEqual(x[3]["cumulative_frame_delta_vs_floor"],[0,0,-1,-2,-3])
    def test_missing_duplicate(self):
        for data in (self.rows()[:-1], self.rows()+self.rows()[:1]):
            with self.assertRaises(ValueError):reconcile(data)
    def test_invalid_rate(self):
        rows=self.rows();rows[0]["actual_rates"]=[44100]*5
        with self.assertRaises(ValueError):reconcile(rows)
if __name__=="__main__":unittest.main()
