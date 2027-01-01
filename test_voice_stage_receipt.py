import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from voice_stage_receipt import STAGES, review

PLAN={"owner":"A","answer_id":"part1","clock_id":"fixture-monotonic"}
def event(stage, ns, owner="A", id="part1", kind="answer"):
    return {"owner":owner,"id":id,"kind":kind,"stage":stage,"ns":ns}
def trace(events,final=40):
    return {"clock_id":PLAN["clock_id"],"events":sorted(events,key=lambda e:e["ns"]),"final_ns":final}

class StageTests(unittest.TestCase):
    def test_exhaustive_boundary_attribution(self):
        # 126 monotone chains, including exact ties at the terminal.
        count=0
        for times in itertools.combinations_with_replacement(range(0,60,10),4):
            a=review(PLAN,trace([event(s,t) for s,t in zip(STAGES,times)]))
            self.assertEqual(a["verdict"],"early_answer" if times[-1]<40 else "final_or_later")
            self.assertEqual(a["first_observed_at_or_after_final"],next((s for s,t in zip(STAGES,times) if t>=40),None))
            self.assertEqual(list(a["stage_delay_ns"].values()),[b-a for a,b in zip(times,times[1:])])
            count+=1
        self.assertEqual(count,126)

    def test_progress_and_other_task_do_not_credit_answer(self):
        work=[event("rendered",5,id="progress",kind="progress"),event("rendered",6,owner="B")]
        for i,stage in enumerate(STAGES):work.append(event(stage,20+i*10))
        receipt=review(PLAN,trace(work))
        self.assertEqual(receipt["verdict"],"final_or_later")
        self.assertEqual(receipt["first_selected_progress_rendered_ns"],5)
        self.assertEqual(receipt["other_events"],1)
        self.assertEqual(receipt["first_observed_at_or_after_final"],"synth_ready")

    def test_missing_stages_are_unavailable(self):
        events=[event("produced",1),event("rendered",2)]
        report=review(PLAN,trace(events))
        self.assertEqual(report["verdict"],"unavailable")
        self.assertEqual(report["missing"],["handed_off","synth_ready"])
        self.assertTrue(all(v is None for v in report["stage_delay_ns"].values()))

    def test_inconsistent_trace_is_not_evidence(self):
        for bad in [trace([event("rendered",1),event("produced",2)]),
                    trace([event("produced",1),event("produced",2)]),
                    trace([event("produced",1,kind="progress")]),
                    {**trace([]),"clock_id":"other"},
                    trace([event("produced",True)])]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):review(PLAN,bad)

    def test_cli_pinned_plan_and_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"p.json";t=Path(d)/"trace.json"
            p.write_text(json.dumps(PLAN),encoding="utf8");pin=hashlib.sha256(p.read_bytes()).hexdigest()
            for times,code in [([1,2,3,4],0),([1,2,3,40],1),([1,2],2)]:
                t.write_text(json.dumps(trace([event(s,v) for s,v in zip(STAGES,times)])),encoding="utf8")
                before=t.read_bytes()
                cmd=[sys.executable,"-S","-B",str(Path(__file__).with_name("voice_stage_receipt.py")),str(p),str(t),"--require-plan-sha256"]
                for digest,expected in [(pin,code),("0"*64,2)]:
                    r=subprocess.run(cmd+[digest],capture_output=True,timeout=5)
                    self.assertEqual(r.returncode,expected,r.stderr)
                    self.assertEqual(t.read_bytes(),before)
                self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),pin)

    def test_batch_matches_independent_single_reports_and_named_owners(self):
        from voice_stage_receipt import review_batch
        import random
        rng=random.Random(8391)
        identities=[("A","part1"),("B","part1"),("A","part2")]
        plan={"clock_id":PLAN["clock_id"],"answers":[{"owner":a,"answer_id":b} for a,b in identities]}
        for trial in range(128):
            events=[event("rendered",0,"A","progress",kind="progress"),
                    event("rendered",1,"B","progress",kind="progress"),
                    event("rendered",2,"C","part1")]
            # Missing independently chosen stages and exact boundary ties.
            for owner,ident in identities:
                times=sorted(rng.randrange(0,81,10) for _ in STAGES)
                events.extend(event(s,t,owner,ident) for s,t in zip(STAGES,times) if rng.randrange(5))
            t=trace(events)
            actual=review_batch(plan,t)
            expected=[review({"owner":a,"answer_id":b,"clock_id":PLAN["clock_id"]},t)
                      for a,b in identities]
            self.assertEqual([r["receipt"] for r in actual["answers"]],expected)
            for key in ("early_answer","final_or_later","unavailable"):
                self.assertEqual(actual["counts"][key],sum(r["verdict"]==key for r in expected))
            self.assertEqual(actual["verdict"],"unavailable" if actual["counts"]["unavailable"]
                             else "final_or_later" if actual["counts"]["final_or_later"] else "early_answer")

    def test_batch_incomplete_late_and_progress_are_distinct(self):
        from voice_stage_receipt import review_batch
        plans={"clock_id":PLAN["clock_id"],"answers":[{"owner":"A","answer_id":"part1"},{"owner":"B","answer_id":"part1"}]}
        events=[event(s,i*10,"A") for i,s in enumerate(STAGES)]
        events.extend(event(s,10+i*10,"B") for i,s in enumerate(STAGES))
        events.extend([event("rendered",1,"A","other",kind="progress"),
                       event("rendered",2,"B","progress",kind="progress")])
        both=review_batch(plans,trace(events))
        self.assertEqual(both["verdict"],"final_or_later")
        self.assertEqual([e["receipt"]["verdict"] for e in both["answers"]],["early_answer","final_or_later"])
        self.assertEqual(both["answers"][0]["receipt"]["other_events"],5)
        incomplete=review_batch(plans,trace([e for e in events if not (e["owner"]=="B" and e["stage"]=="handed_off")]))
        self.assertEqual(incomplete["verdict"],"unavailable")
        self.assertEqual(incomplete["answers"][1]["receipt"]["missing"],["handed_off"])
        for p,t in [
            ({**plans,"answers":plans["answers"]*2},trace(events)),
            (plans,trace(events+[event("rendered",50,"B")])),
            (plans,trace(events+[event("rendered",50,"B","part1",kind="progress")])),
            (plans,{**trace(events),"clock_id":"unmapped"})]:
            with self.assertRaises(ValueError):review_batch(p,t)

    def test_batch_cli_pin_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            p,t=Path(d)/"p.json",Path(d)/"t.json"
            plan={"clock_id":PLAN["clock_id"],"answers":[{"owner":"A","answer_id":"part1"},{"owner":"B","answer_id":"part1"}]}
            raw=json.dumps(plan).encode();p.write_bytes(raw)
            cmd=[sys.executable,"-S","-B",str(Path(__file__).with_name("voice_stage_receipt.py")),
                 str(p),str(t),"--batch","--require-plan-sha256",hashlib.sha256(raw).hexdigest()]
            a=[event(s,i+1,"A") for i,s in enumerate(STAGES)]
            for times,code in (([1,2,3,4],0),([1,2,3,40],1),([1,2,3],2)):
                t.write_text(json.dumps(trace(a+[event(s,i,"B") for s,i in zip(STAGES,times)])))
                before=t.read_bytes();r=subprocess.run(cmd,capture_output=True)
                self.assertEqual(r.returncode,code,r.stderr);self.assertEqual(t.read_bytes(),before)
                self.assertEqual(p.read_bytes(),raw)
