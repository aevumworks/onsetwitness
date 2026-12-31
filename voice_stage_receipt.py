"""Attribute selected-answer delays in a single-clock offline instrumented trace."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

STAGES = ("produced", "handed_off", "synth_ready", "rendered")


def integer(x):
    return type(x) is int and 0 <= x <= 2**63-1


def review(plan, trace):
    """IDs are assigned by the independent fixture, not inferred from speech."""
    if not isinstance(plan, dict) or set(plan) != {"owner", "answer_id", "clock_id"}:
        raise ValueError("invalid plan")
    if not all(isinstance(v, str) and v for v in plan.values()):
        raise ValueError("invalid plan identity")
    if not isinstance(trace, dict) or set(trace) != {"clock_id", "events", "final_ns"}:
        raise ValueError("invalid trace")
    if trace["clock_id"] != plan["clock_id"] or not integer(trace["final_ns"]):
        raise ValueError("unmapped clock or final event")
    if not isinstance(trace["events"], list):
        raise ValueError("invalid events")
    selected = {}
    progress_rendered = []
    others = 0
    previous = -1
    for event in trace["events"]:
        if not isinstance(event, dict) or set(event) != {"owner", "id", "kind", "stage", "ns"}:
            raise ValueError("invalid event")
        if not all(isinstance(event[k], str) and event[k] for k in ("owner", "id")):
            raise ValueError("invalid event identity")
        if event["kind"] not in ("answer", "progress") or event["stage"] not in STAGES:
            raise ValueError("invalid event category")
        stamp = event["ns"]
        if not integer(stamp) or stamp < previous:
            raise ValueError("event clock is not monotone")
        previous = stamp
        if event["owner"] != plan["owner"] or event["id"] != plan["answer_id"]:
            if event["kind"] == "progress" and event["owner"] == plan["owner"] and event["stage"] == "rendered":
                progress_rendered.append(stamp)
            else:
                others += 1
            continue
        if event["kind"] != "answer":
            raise ValueError("answer identity reused as progress")
        stage = event["stage"]
        if stage in selected:
            raise ValueError("duplicate selected stage")
        selected[stage] = stamp
    present = [stage for stage in STAGES if stage in selected]
    if list(selected) != present:
        raise ValueError("selected stages contradict causal order")
    missing = [stage for stage in STAGES if stage not in selected]
    final = trace["final_ns"]
    stages = {stage: selected.get(stage) for stage in STAGES}
    delays = {a+"_to_"+b: (selected[b]-selected[a] if a in selected and b in selected else None)
              for a,b in zip(STAGES,STAGES[1:])}
    if missing:
        verdict = "unavailable"
    else:
        verdict = "early_answer" if selected["rendered"] < final else "final_or_later"
    first_not_early = next((stage for stage in STAGES if stage in selected and selected[stage] >= final), None)
    return {"verdict":verdict,"selected_stage_ns":stages,"missing":missing,
            "stage_delay_ns":delays,"final_ns":final,"first_observed_at_or_after_final":first_not_early,
            "first_selected_progress_rendered_ns":min(progress_rendered,default=None),"other_events":others}


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError('duplicate JSON key')
        obj[key] = value
    return obj


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--require-plan-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        raw = args.plan.read_bytes()
        if hashlib.sha256(raw).hexdigest() != args.require_plan_sha256:
            raise ValueError("plan hash mismatch")
        result = review(json.loads(raw,object_pairs_hook=unique_object),
                        json.loads(args.trace.read_bytes(),object_pairs_hook=unique_object))
    except (ValueError, OSError) as exc:
        result = {"verdict":"unavailable","error":str(exc)}
    print(json.dumps(result,sort_keys=True))
    return {"early_answer":0,"final_or_later":1,"unavailable":2}[result["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
