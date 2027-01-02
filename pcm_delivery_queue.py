"""Bounded receiver-owned PCM queue with revalidation after a consumer await.

A single event-loop owner calls each synchronous method. Returned committed
bytes must be handed to the next sink synchronously; no device I/O here.
"""
from collections import deque
from dataclasses import dataclass
import hashlib
from pcm_fragment_floor import PCMFragmentFloor


@dataclass(frozen=True)
class Reservation:
    generation:int
    position:int
    frames:int
    payload:bytes


class PCMDeliveryQueue:
    def __init__(self,max_queued_frames=4096,max_fragment_bytes=65536):
        if type(max_queued_frames) is not int or not 1<=max_queued_frames<=1_000_000:
            raise ValueError("queue frame budget")
        self.capacity=max_queued_frames
        self.floor=PCMFragmentFloor(max_fragment_bytes)
        self.grant=None
        self.pending=deque()
        self.reserved=None
        self.queued_frames=0
        self.emitted_frames=0
        self.dropped_frames=0
        self.emitted_digest=hashlib.sha256()
        self.cancelled=True

    def begin(self,owner,channels,rate,*,expected_frames=None):
        # Validate first: a malformed replacement must not discard the old queue.
        grant=self.floor.begin(owner,channels,rate,expected_frames=expected_frames)
        self.pending.clear();self.reserved=None;self.queued_frames=0
        self.emitted_frames=0;self.dropped_frames=0;self.emitted_digest=hashlib.sha256()
        self.grant=grant;self.cancelled=False
        return grant

    def enqueue(self,grant,seq,fragment):
        if grant is not self.grant or self.cancelled or self.floor.closed:return "stale_or_closed"
        if type(seq) is not int or seq!=self.floor.next_seq:return "wrong_sequence"
        if type(fragment) is not bytes or not 1<=len(fragment)<=self.floor.limit:return "invalid_fragment"
        width=2*grant.channels
        # Reserve capacity before advancing fragment sequence or consuming carry.
        ready=(len(self.floor.carry)+len(fragment))//width
        if ready+self.queued_frames>self.capacity:return "backpressure"
        start=self.floor.frames
        result,complete=self.floor.feed(grant,seq,fragment)
        if result!="accepted":return result
        if complete:
            self.pending.append(Reservation(grant.generation,start,ready,complete))
            self.queued_frames+=ready
        return result

    def finish(self,grant,count):
        if grant is not self.grant or self.cancelled:return "stale_or_closed"
        return self.floor.finish(grant,count)

    def cancel(self,grant):
        if grant is not self.grant or self.cancelled:return "stale_or_closed"
        self.cancelled=True;self.floor.closed=True;self.floor.carry=b""
        self.dropped_frames+=self.queued_frames
        self.pending.clear();self.reserved=None;self.queued_frames=0
        return "accepted"

    def reserve(self):
        # The reservation remains in capacity accounting until commit/cancel.
        if self.cancelled or self.reserved is not None or not self.pending:return None
        self.reserved=self.pending.popleft()
        return self.reserved

    def commit(self,reservation):
        # Revalidate at the sink boundary, not only before the consumer awaited.
        if self.cancelled or reservation is None or reservation is not self.reserved:
            return "stale_or_unknown",b""
        if self.grant is None or reservation.generation!=self.grant.generation or reservation.position!=self.emitted_frames:
            return "stale_or_unknown",b""
        self.reserved=None;self.queued_frames-=reservation.frames
        self.emitted_frames+=reservation.frames;self.emitted_digest.update(reservation.payload)
        return "committed",reservation.payload

    def receipt(self):
        return {"generation":self.grant.generation if self.grant else 0,
                "accepted_frames":self.floor.frames,"queued_frames":self.queued_frames,
                "committed_frames":self.emitted_frames,"dropped_frames":self.dropped_frames,
                "committed_sha256":self.emitted_digest.hexdigest(),
                "producer_closed":self.floor.closed,"cancelled":self.cancelled}
