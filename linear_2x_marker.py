"""Diagnostic piecewise-linear 2x marker interpolator; not a speech resampler."""
import math

class Linear2xMarker:
    """Trusted local grant; one pending sample, explicit last-point extrapolation."""
    def __init__(self):
        self.grant=None;self.prev=None;self.last=None
    def begin(self):
        self.grant=object();self.prev=None;self.last=None
        return self.grant
    def push(self,grant,values):
        if grant is not self.grant or grant is None:return []
        if not isinstance(values,(list,tuple)) or len(values)>65536 or any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>1 for v in values):
            raise ValueError("marker sample")
        out=[]
        for v in values:
            if self.last is not None:
                out.extend((self.last,(self.last+v)/2))
            self.prev,self.last=self.last,v
        return out
    def finish(self,grant):
        if grant is not self.grant or grant is None:return []
        out=[] if self.last is None else [self.last,self.last if self.prev is None else self.last+(self.last-self.prev)/2]
        self.grant=None;self.prev=None;self.last=None
        return out
