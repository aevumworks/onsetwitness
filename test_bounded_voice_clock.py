import hashlib
import json
import random
from pathlib import Path
import tempfile
import unittest
from bounded_voice_clock import offset_window,review,main

def trip(a,b,c,d):
    return {k:[v,v] for k,v in zip(("a","b","c","d"),(a,b,c,d))}
def plan(same=False):
    return {"response_id":"turn","owner":"A","answer_id":"x","receiver_clock":"client","final_clock":"client" if same else "worker","max_offset_change_ns":0}
def marker(lo,hi,owner="A",kind="answer",answer_id="x"):
    return {"response_id":"turn","owner":owner,"answer_id":answer_id,"kind":kind,"clock":"client","ns":[lo,hi]}
def trace(rows,same=False):
    return {"final":{"response_id":"turn","clock":"client" if same else "worker","kind":"client-observed-final" if same else "server-final","ns":[500,500]},"markers":rows,"calibrations":[] if same else [trip(100,143,145,115),trip(200,244,246,212)]}

class ClockTest(unittest.TestCase):
    def test_dreamer_interval(self):
        self.assertEqual(offset_window(trace([])["calibrations"],0),(34,43))
        for interval,verdict in (((450,455),"early"),((459,465),"inconclusive"),((470,476),"at-or-after"),((457,457),"inconclusive"),((466,466),"at-or-after")):
            report=review(plan(),trace([marker(1,1,kind="progress"),marker(2,2,owner="B"),marker(*interval)]))
            self.assertEqual(report["final_receiver_ns"],[457,466])
            self.assertEqual(report["verdict"],verdict)
    def test_uncertainty_and_drift(self):
        trips=[{"a":[99,101],"b":[142,144],"c":[144,146],"d":[114,116]}]
        self.assertEqual(offset_window(trips,5),(23,50))
        p=plan();p["max_offset_change_ns"]=6
        self.assertEqual(review(p,trace([marker(450,455)]))["verdict"],"inconclusive")
    def test_client_final_and_missing(self):
        self.assertEqual(review(plan(True),trace([marker(499,499)],True))["verdict"],"early")
        self.assertEqual(review(plan(True),trace([marker(500,500)],True))["verdict"],"at-or-after")
        with self.assertRaises(ValueError):
            review(plan(),trace([marker(1,1,kind="progress"),marker(2,2,owner="B")]))
        t=trace([marker(1,1)]);t["final"]["response_id"]="unrelated"
        with self.assertRaises(ValueError):
            review(plan(),t)
    def test_inconsistent_bounds(self):
        for trips in ([trip(100,150,160,99)],[trip(100,140,130,120)],[trip(100,143,145,115),trip(200,212,214,216)]):
            with self.assertRaises(ValueError):
                offset_window(trips,0)
    def test_seeded_feasible_intervals_never_false_conclusive(self):
        rng=random.Random(540)
        for i in range(1000):
            actual_offset=rng.randint(-100,100)
            drift=rng.randint(0,10)
            trips=[]
            for n in range(3):
                a=1000+n*100
                receive=a+rng.randint(0,20)
                sent=receive+rng.randint(0,20)
                d=sent+rng.randint(0,20)
                local_offset=actual_offset+rng.randint(-drift,drift)
                true={"a":a,"b":receive+local_offset,"c":sent+local_offset,"d":d}
                trips.append({k:[v-rng.randint(0,5),v+rng.randint(0,5)] for k,v in true.items()})
            lo,hi=offset_window(trips,drift)
            self.assertLessEqual(lo,actual_offset)
            self.assertGreaterEqual(hi,actual_offset)
            final_client=2000
            real_marker=final_client+rng.randint(-20,20)
            p=plan();p["max_offset_change_ns"]=drift
            t=trace([marker(real_marker-rng.randint(0,4),real_marker+rng.randint(0,4))])
            t["calibrations"]=trips
            worker_final=final_client+actual_offset
            t["final"]["ns"]=[worker_final-rng.randint(0,4),worker_final+rng.randint(0,4)]
            result=review(p,t)
            if result["verdict"]=="early":self.assertLess(real_marker,final_client)
            elif result["verdict"]=="at-or-after":self.assertGreaterEqual(real_marker,final_client)

    def test_pin_and_inconclusive_exit(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"plan";t=Path(d)/"trace"
            raw=json.dumps(plan()).encode();p.write_bytes(raw);t.write_text(json.dumps(trace([marker(459,465)])))
            self.assertEqual(main([str(p),str(t),"--plan-sha256",hashlib.sha256(raw).hexdigest()]),2)
            self.assertEqual(main([str(p),str(t),"--plan-sha256","0"*64]),2)
