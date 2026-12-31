"""Replay the recorded official browser witness without claiming a fresh render."""
import hashlib
import json
from pathlib import Path
import unittest

EVIDENCE=Path(__file__).with_name("observed-rendered-voice-markers.json")
PIN="0e000d68ea21a6330870df5fe60a4ea38649e7ea9bffcfd26033d6557c9a45b6"

class RenderedEvidenceTests(unittest.TestCase):
    def test_recorded_native_marker_clock_and_ownership(self):
        raw=EVIDENCE.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),PIN)
        r=json.loads(raw)
        self.assertTrue(r["actual_offline_renderer"]);self.assertFalse(r["hardware_audio"])
        rows=r["cases"]
        self.assertEqual([(x["case"],x["exit"]) for x in rows],[("early",0),("final_only",1),("progress_only",1),("cancel_clean",0),("cancel_naive",1),("wrong_owner_mix",1)])
        expected=[
            ("before_final",128,512,[("progress",0,128),("a_head",128,256),("a_tail",768,896)],[],[]),
            ("final_or_late_only",768,512,[("progress",0,128),("a_head",768,896),("a_tail",896,1024)],[],[]),
            ("no_answer_audio",None,512,[("progress",0,128)],[],[]),
            ("before_cancel",0,128,[("a_head",0,128)],[],[]),
            ("before_cancel",0,128,[("a_head",0,128),("a_tail",128,256)],["a_tail"],[]),
            ("before_final",0,512,[("a_head",0,128),("a_tail",128,256),("b_head",384,512)],[],["b_head"]),
        ]
        for row,(kind,first,terminal,events,late,wrong) in zip(rows,expected):
            q=row["report"]
            self.assertEqual((q["classification"],q["first_answer_frame"],q["terminal_frame"]),(kind,first,terminal))
            self.assertEqual([(e["id"],e["start"],e["end"]) for e in q["events"]],events)
            self.assertEqual(q["after_cancel"],late);self.assertEqual(q["wrong_owner"],wrong)
            self.assertEqual(q["unknown_nonzero_frames"],0)
            self.assertEqual(q["matched"],row["exit"]==0)
            self.assertFalse(q["hardware_audio_measured"])
