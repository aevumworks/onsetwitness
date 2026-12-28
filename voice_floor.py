"""Single receiver-owned audio floor. No audio device or network is opened.

Use only local trusted generation assignments. Commit an accepted chunk
synchronously at the receiver boundary; an async downstream buffer needs
its own generation check. Already committed bytes cannot be recalled.
"""
from dataclasses import dataclass
import hashlib


@dataclass(frozen=True)
class Grant:
    generation: int
    owner: str


class VoiceFloor:
    def __init__(self, *, max_chunk_bytes=65536):
        if type(max_chunk_bytes) is not int or not 1<=max_chunk_bytes<=1048576:
            raise ValueError("chunk byte budget")
        self.max_chunk_bytes=max_chunk_bytes
        self.generation=0
        self.grant=None
        self.next_seq=0
        self.expected=None
        self.closed=True
        self.digest=hashlib.sha256()
        self.bytes=0

    def begin(self, owner, *, expected_chunks=None):
        if type(owner) is not str or not 0<len(owner)<=128:
            raise ValueError("owner")
        if expected_chunks is not None and (type(expected_chunks) is not int or expected_chunks<0):
            raise ValueError("expected count")
        self.generation+=1
        self.grant=Grant(self.generation,owner)
        self.next_seq=0
        self.expected=expected_chunks
        self.closed=False
        self.digest=hashlib.sha256()
        self.bytes=0
        return self.grant

    def _check(self, grant):
        if type(grant) is not Grant or type(grant.generation) is not int or type(grant.owner) is not str:
            return "invalid_grant"
        if self.grant is None or grant.generation!=self.generation:
            return "stale_or_unknown_generation"
        if grant.owner!=self.grant.owner:
            return "wrong_owner"
        if self.closed: return "closed"
        return None

    def audio(self, grant, seq, pcm):
        rejected=self._check(grant)
        if rejected: return rejected
        if type(seq) is not int or seq<0:
            return "invalid_sequence"
        if seq!=self.next_seq:
            return "duplicate" if seq<self.next_seq else "gap"
        if self.expected is not None and seq>=self.expected:
            return "excess"
        if type(pcm) is not bytes or not 0<len(pcm)<=self.max_chunk_bytes or len(pcm)%2:
            return "invalid_pcm16"
        self.digest.update(pcm)
        self.bytes+=len(pcm)
        self.next_seq+=1
        return "accepted"

    def finish(self, grant, count):
        rejected=self._check(grant)
        if rejected: return rejected
        if type(count) is not int or count!=self.next_seq or (
                self.expected is not None and count!=self.expected):
            return "incomplete"
        self.closed=True
        return "accepted"

    def receipt(self):
        return {"generation":self.generation,"owner":self.grant.owner if self.grant else None,
                "accepted_chunks":self.next_seq,"accepted_bytes":self.bytes,
                "sha256": self.digest.hexdigest(),"closed":self.closed,
                "declared_expected_chunks":self.expected}
