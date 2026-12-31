import copy,io,struct,unittest,wave
from voice_stream_marker_receipt import review
from voice_stream_marker_trial import MARKERS

def plan(final=600,cancel=None,req=("a_head","a_tail")):
    return {"sample_rate":16000,"frames":1000,"owner":"A","final_frame":final,"cancel_frame":cancel,"markers":MARKERS,"required":list(req)}

def audio(events,rate=16000):
    s=[0]*1000
    for start,name in events:s[start:start+32]=next(x["samples"] for x in MARKERS if x["id"]==name)
    b=io.BytesIO()
    with wave.open(b,"wb") as f:
        f.setparams((1,2,rate,0,"NONE","not compressed"));f.writeframes(struct.pack("<1000h",*s))
    return b.getvalue()

class Tests(unittest.TestCase):
    def test_progress_is_not_answer(self):
        r=review(plan(),audio([(10,"progress"),(650,"a_head"),(700,"a_tail")]))
        self.assertFalse(r["matched"]);self.assertEqual(r["classification"],"final_or_late_only")
    def test_complete_marker_at_boundary(self):
        self.assertTrue(review(plan(),audio([(568,"a_head"),(700,"a_tail")]))["matched"])
        self.assertFalse(review(plan(),audio([(569,"a_head"),(700,"a_tail")]))["matched"])
    def test_wrong_owner_and_post_cancel_separate(self):
        r=review(plan(final=None,cancel=450,req=("a_head",)),audio([(50,"b_head"),(100,"a_head"),(440,"a_tail")]))
        self.assertFalse(r["matched"]);self.assertEqual(r["wrong_owner"],["b_head"]);self.assertEqual(r["after_cancel"],["a_tail"])
    def test_required_order_and_duplicate(self):
        r=review(plan(),audio([(100,"a_tail"),(700,"a_head")]))
        self.assertFalse(r["matched"]);self.assertFalse(r["required_order_matches"])
        r=review(plan(),audio([(100,"a_head"),(150,"a_head"),(700,"a_tail")]))
        self.assertEqual(r["duplicates"],["a_head"]);self.assertFalse(r["matched"])
    def test_wrong_clock_and_duplicate_marker(self):
        with self.assertRaises(ValueError):review(plan(),audio([],8000))
        p=copy.deepcopy(plan());p["markers"][1]["samples"]=p["markers"][0]["samples"]
        with self.assertRaises(ValueError):review(p,audio([]))
