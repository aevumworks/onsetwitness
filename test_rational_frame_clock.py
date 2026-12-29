import unittest
from rational_frame_clock import reconcile
def receipt(widths,counts):
    return reconcile(dict(source_rate=24000,output_rate=44100,source_frames=widths),
                     [dict(ordinal=i,decoded_frames=n) for i,n in enumerate(counts)])
class ClockTests(unittest.TestCase):
    def test_observed_chrome_controls(self):
        rows=[receipt([2401]*80,[4411]*80),receipt([2400]*79+[2480],[4410]*79+[4557]),receipt([192080],[352946])]
        self.assertEqual([r["matched"] for r in rows],[False,True,False])
        self.assertEqual([r["final_delta_frames"] for r in rows],[-67,0,-1])
    def test_final_count_can_hide_boundary_slide(self):
        r=receipt([2401,2401],[4412,4411])
        self.assertEqual(r["final_delta_frames"],0)
        self.assertEqual(r["mismatched_boundaries"],1)
        self.assertFalse(r["matched"])
    def test_exact_cumulative_rounding(self):
        self.assertTrue(receipt([2401,2401],[4411,4412])["matched"])
    def test_roster_validation(self):
        with self.assertRaises(ValueError):receipt([2400],[4410,0])
        with self.assertRaises(ValueError):receipt([True],[1])
        with self.assertRaises(ValueError):receipt([2400],[-1])
        with self.assertRaises(ValueError):reconcile(dict(source_rate=24000,output_rate=44100,source_frames=[2400]),[dict(ordinal=1,decoded_frames=4410)])
    def test_long_clock(self):
        widths=[2401]*10000
        n=lambda i:i*2401*44100//24000
        self.assertTrue(receipt(widths,[n(i+1)-n(i) for i in range(len(widths))])["matched"])
if __name__=="__main__":unittest.main()
