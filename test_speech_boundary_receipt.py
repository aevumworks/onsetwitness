import unittest
from speech_boundary_receipt import review
class Boundary(unittest.TestCase):
    def test_late(self):
        r=review("Hello! Next",[6],["Hello!"," N","ext"],["","",""],1)
        self.assertEqual(r["expected_first"],2);self.assertIsNone(r["observed_first"]);self.assertFalse(r["matches"])
    def test_explicit(self):
        self.assertTrue(review("Hello! Next",[6],["Hello!"," N","ext"],["","Hello!",""],1)["matches"])
    def test_early_wrong(self):
        self.assertFalse(review("Hello! Next",[6],["Hello!"," N","ext"],["Hello!","",""],1)["matches"])
        self.assertFalse(review("Hello! Next",[6],["Hello!"," N","ext"],["","HeLlo!",""],1)["matches"])
    def test_malformed(self):
        with self.assertRaises(ValueError):review("abc",[4],["abc"],[""],1)
if __name__=="__main__":unittest.main()
