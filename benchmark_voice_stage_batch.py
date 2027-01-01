"""Compare the prior single-answer receipt with one batch over invented events."""
import importlib.util,sys,pathlib,time,json,hashlib,random,statistics
sys.path.insert(0,str(pathlib.Path.cwd()))
spec=importlib.util.spec_from_file_location("baseline",sys.argv[1]);old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
from voice_stage_receipt import STAGES,review_batch
rng=random.Random(95)
def fixture(n,background):
    answers=[{"owner":f"agent-{i%8}","answer_id":f"clause-{i}"} for i in range(n)]
    plan={"clock_id":"local-fixture","answers":answers}
    events=[]
    for a in answers:
        offset=rng.randrange(100)
        for j,stage in enumerate(STAGES):
            if rng.randrange(30):events.append({"owner":a["owner"],"id":a["answer_id"],"kind":"answer","stage":stage,"ns":offset+j*10})
    for j in range(background):
        events.append({"owner":f"agent-{j%8}","id":f"background-{j}","kind":"progress" if j%2 else "answer","stage":"rendered","ns":rng.randrange(150)})
    events.sort(key=lambda e:e['ns'])
    return plan,{"clock_id":"local-fixture","events":events,"final_ns":100}
def compare_single(plan,trace):
    return [old.review({**a,"clock_id":plan["clock_id"]},trace) for a in plan["answers"]]
for _ in range(40):
    p,t=fixture(8,20);assert compare_single(p,t)==[a["receipt"] for a in review_batch(p,t)["answers"]]
p,t=fixture(128,50000);times=[[],[]];raw=None
for i in range(3):
    for k in (0,1) if not i%2 else (1,0):
        start=time.perf_counter()
        result=compare_single(p,t) if k==0 else [a["receipt"] for a in review_batch(p,t)["answers"]]
        times[k].append(time.perf_counter()-start)
        b=json.dumps(result,sort_keys=True,separators=(",",":")).encode()
        if raw is None:raw=b
        assert raw==b
a,b=map(statistics.median,times)
print(json.dumps(dict(events=len(t["events"]),answers=len(p["answers"]),single_seconds=a,batch_seconds=b,speedup=a/b,result_sha256=hashlib.sha256(raw).hexdigest()),sort_keys=True))
