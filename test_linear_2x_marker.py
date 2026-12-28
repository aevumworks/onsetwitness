import unittest
from linear_2x_marker import Linear2xMarker

class LinearMarkerTests(unittest.TestCase):
    def test_all_partitions(self):
        source=[0,.25,.25,-.25,-.25,0]
        expected=[0,.125,.25,.25,.25,0,-.25,-.25,-.25,-.125,0,.125]
        for bits in range(32):
            r=Linear2xMarker();g=r.begin();out=[];start=0
            for i in range(1,7):
                if i==6 or bits&(1<<(i-1)):
                    out+=r.push(g,source[start:i]);start=i
            out+=r.finish(g)
            self.assertEqual(out,expected)
    def test_no_cross_grant_lookahead(self):
        r=Linear2xMarker();a=r.begin()
        self.assertEqual(r.push(a,[.25]),[])
        b=r.begin()
        self.assertEqual(r.push(a,[-.25]),[])
        self.assertEqual(r.finish(a),[])
        self.assertEqual(r.push(b,[-.25,.25]),[-.25,0])
        self.assertEqual(r.finish(b),[.25,.5])
