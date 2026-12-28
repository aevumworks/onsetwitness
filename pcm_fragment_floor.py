"""Frame arbitrary PCM16LE transport fragments inside a receiver-owned generation."""
from dataclasses import dataclass
import hashlib

@dataclass(frozen=True)
class PCMGrant:
    generation:int
    owner:str
    channels:int
    sample_rate:int

class PCMFragmentFloor:
    """Trusted local grants only; returned complete frames must be committed
    synchronously or revalidated by an asynchronous consumer."""
    def __init__(self, max_fragment_bytes=65536):
        if type(max_fragment_bytes) is not int or not 1<=max_fragment_bytes<=1048576:
            raise ValueError("fragment budget")
        self.limit=max_fragment_bytes
        self.generation=0
        self.grant=None
        self.closed=True
        self.carry=b""
        self.next_seq=0
        self.frames=0
        self.expected_frames=None
        self.digest=hashlib.sha256()
    def begin(self,owner,channels,sample_rate,*,expected_frames=None):
        if type(owner) is not str or not owner or len(owner)>128 or type(channels) is not int or not 1<=channels<=8 or type(sample_rate) is not int or not 8000<=sample_rate<=192000:
            raise ValueError("grant format")
        if expected_frames is not None and (type(expected_frames) is not int or expected_frames<0):
            raise ValueError("expected frames")
        self.generation+=1
        self.grant=PCMGrant(self.generation,owner,channels,sample_rate)
        self.carry=b"";self.next_seq=0;self.frames=0;self.closed=False
        self.expected_frames=expected_frames;self.digest=hashlib.sha256()
        return self.grant
    def feed(self,grant,seq,fragment):
        if grant is not self.grant or self.closed:return "stale_or_closed",b""
        if type(seq) is not int or seq!=self.next_seq:return "wrong_sequence",b""
        if type(fragment) is not bytes or not 1<=len(fragment)<=self.limit:return "invalid_fragment",b""
        width=2*grant.channels
        pending=self.carry+fragment
        end=len(pending)//width*width
        count=end//width
        if self.expected_frames is not None and self.frames*width+len(pending)>self.expected_frames*width:
            return "excess",b""
        complete=pending[:end]
        self.carry=pending[end:];self.next_seq+=1;self.frames+=count;self.digest.update(complete)
        return "accepted",complete
    def finish(self,grant,count):
        if grant is not self.grant or self.closed:return "stale_or_closed"
        if type(count) is not int or count!=self.next_seq:return "wrong_sequence"
        if self.carry:return "partial_frame"
        if self.expected_frames is not None and self.frames!=self.expected_frames:return "incomplete"
        self.closed=True;return "accepted"
    def receipt(self):
        return {"generation":self.generation,"fragments":self.next_seq,"frames":self.frames,
                "carry_bytes":len(self.carry),"sha256":self.digest.hexdigest(),"closed":self.closed,
                "expected_frames":self.expected_frames}
