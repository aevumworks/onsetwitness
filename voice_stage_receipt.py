"""Attribute selected-answer delays in a single-clock offline instrumented trace."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

STAGES = ("produced", "handed_off", "synth_ready", "rendered")


def integer(x):
    return type(x) is int and 0 <= x <= 2**63-1


def _report(selected, final, progress, others):
    present = [stage for stage in STAGES if stage in selected]
    if list(selected) != present:
        raise ValueError("selected stages contradict causal order")
    missing = [stage for stage in STAGES if stage not in selected]
    stages = {stage: selected.get(stage) for stage in STAGES}
    delays = {a+"_to_"+b: (selected[b]-selected[a] if a in selected and b in selected else None)
              for a,b in zip(STAGES,STAGES[1:])}
    verdict = ("unavailable" if missing else
               "early_answer" if selected["rendered"] < final else "final_or_later")
    first_not_early = next((stage for stage in STAGES if stage in selected and selected[stage] >= final), None)
    return {"verdict":verdict,"selected_stage_ns":stages,"missing":missing,
            "stage_delay_ns":delays,"final_ns":final,"first_observed_at_or_after_final":first_not_early,
            "first_selected_progress_rendered_ns":progress,"other_events":others}


def _review_many(clock, identities, trace):
    if not isinstance(trace, dict) or set(trace) != {"clock_id", "events", "final_ns"}:
        raise ValueError("invalid trace")
    if trace["clock_id"] != clock or not integer(trace["final_ns"]):
        raise ValueError("unmapped clock or final event")
    if not isinstance(trace["events"], list):
        raise ValueError("invalid events")
    selected = {pair:{} for pair in identities}
    owners = {owner for owner,_ in identities}
    progress_first = {}
    progress_count = dict.fromkeys(owners,0)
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
        owner=event["owner"]
        pair=(owner,event["id"])
        if pair in selected:
            if event["kind"] != "answer":
                raise ValueError("answer identity reused as progress")
            stage=event["stage"]
            if stage in selected[pair]:
                raise ValueError("duplicate selected stage")
            selected[pair][stage]=stamp
        elif event["kind"]=="progress" and owner in owners and event["stage"]=="rendered":
            progress_first.setdefault(owner,stamp)
            progress_count[owner]+=1
    # The trace was validated in recorder order, not timestamp-sorted here.
    # Per-answer counts retain the single-query scope: other answers remain
    # other events, even when independently selected in the same batch.
    total=len(trace["events"])
    return [_report(selected[pair],trace["final_ns"],progress_first.get(pair[0]),
                    total-len(selected[pair])-progress_count[pair[0]]) for pair in identities]


def review(plan, trace):
    """IDs are assigned by the independent fixture, not inferred from speech."""
    if not isinstance(plan, dict) or set(plan) != {"owner", "answer_id", "clock_id"}:
        raise ValueError("invalid plan")
    if not all(isinstance(v, str) and v for v in plan.values()):
        raise ValueError("invalid plan identity")
    return _review_many(plan["clock_id"],[(plan["owner"],plan["answer_id"])],trace)[0]


def review_batch(plan,trace):
    """Review independently selected answers in one clock and one finalization."""
    if (not isinstance(plan,dict) or set(plan)!={"clock_id","answers"}
            or not isinstance(plan["clock_id"],str) or not plan["clock_id"]
            or not isinstance(plan["answers"],list) or not 1<=len(plan["answers"])<=4096):
        raise ValueError("invalid batch plan")
    identities=[];seen=set()
    for row in plan["answers"]:
        if (not isinstance(row,dict) or set(row)!={"owner","answer_id"}
                or not all(isinstance(v,str) and v for v in row.values())):
            raise ValueError("invalid answer identity")
        pair=(row["owner"],row["answer_id"])
        if pair in seen:raise ValueError("duplicate selected answer")
        seen.add(pair);identities.append(pair)
    receipts=_review_many(plan["clock_id"],identities,trace)
    counts={key:sum(r["verdict"]==key for r in receipts)
            for key in ("early_answer","final_or_later","unavailable")}
    verdict=("unavailable" if counts["unavailable"] else
             "final_or_later" if counts["final_or_later"] else "early_answer")
    return {"verdict":verdict,"counts":counts,"answers":[
        {"owner":owner,"answer_id":ident,"receipt":r}
        for (owner,ident),r in zip(identities,receipts)]}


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
    parser.add_argument("--batch",action="store_true",help="Review multiple selected answers for one finalization.")
    args = parser.parse_args(argv)
    try:
        raw = args.plan.read_bytes()
        if hashlib.sha256(raw).hexdigest() != args.require_plan_sha256:
            raise ValueError("plan hash mismatch")
        result = (review_batch if args.batch else review)(json.loads(raw,object_pairs_hook=unique_object),
                        json.loads(args.trace.read_bytes(),object_pairs_hook=unique_object))
    except (ValueError, OSError) as exc:
        result = {"verdict":"unavailable","error":str(exc)}
    print(json.dumps(result,sort_keys=True))
    return {"early_answer":0,"final_or_later":1,"unavailable":2}[result["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
