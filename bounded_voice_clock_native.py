"""Actual socketpair timestamp calibration plus synthetic event controls."""
import json
import socket
import struct
import threading
import time
from bounded_voice_clock import offset_window,review

def trip(offset):
    # Both endpoints use the same real monotonic clock, with an injected
    # known offset on the local worker. No real device, server or audio.
    worker,client=socket.socketpair()
    error=[]
    def send():
        try:
            with worker:
                if worker.recv(1)!=b"x":raise AssertionError("request")
                b=time.monotonic_ns()+offset
                c=time.monotonic_ns()+offset
                worker.sendall(struct.pack("!qq",b,c))
        except Exception as exc:error.append(exc)
    thread=threading.Thread(target=send)
    thread.start()
    with client:
        client.settimeout(2)
        a=time.monotonic_ns()
        client.sendall(b"x")
        buf=b""
        while len(buf)<16:
            data=client.recv(16-len(buf))
            if not data:raise AssertionError("truncated")
            buf+=data
        d=time.monotonic_ns()
    thread.join(2)
    if error or thread.is_alive():raise AssertionError("worker failure")
    b,c=struct.unpack("!qq",buf)
    return {k:[v,v] for k,v in zip(("a","b","c","d"),(a,b,c,d))}

def replay():
    rows=[]
    for offset in (0,123456789,-7654321,1000000000):
        trips=[trip(offset) for _ in range(8)]
        assert all(offset_window([t],0)[0]<=offset<=offset_window([t],0)[1] for t in trips)
        lo,hi=offset_window(trips,0)
        assert lo<=offset<=hi
        target=time.monotonic_ns()+1000000
        final=[target+offset,target+offset]
        earliest,latest=final[0]-hi,final[1]-lo
        plan={"response_id":"turn","owner":"A","answer_id":"answer","receiver_clock":"client","final_clock":"worker","max_offset_change_ns":0}
        def marker(kind,start,end,owner="A",answer="answer"):
            return {"response_id":"turn","owner":owner,"answer_id":answer,"kind":kind,"clock":"client","ns":[start,end]}
        outcomes=[]
        for name,bounds in (("early",(earliest-2,earliest-1)),("at-or-after",(latest,latest)),("inconclusive",(earliest-1,latest))):
            trace={"final":{"response_id":"turn","clock":"worker","kind":"server-final","ns":final},"calibrations":trips,
                   "markers":[marker("progress",earliest-100,earliest-99),marker("answer",earliest-100,earliest-99,owner="B"),marker("answer",*bounds)]}
            verdict=review(plan,trace)["verdict"]
            assert verdict==name,(name,verdict)
            outcomes.append(verdict)
        rows.append({"injected_offset_ns":offset,"actual_roundtrips":len(trips),"all_bounds_contain_injected_offset":True,"synthetic_event_verdicts":outcomes})
    return {"clock":"one local monotonic clock with injected worker offsets","rows":rows}
if __name__=="__main__":
    print(json.dumps(replay(),sort_keys=True,indent=2))
