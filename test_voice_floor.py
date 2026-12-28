import hashlib
import itertools
import unittest
from voice_floor import VoiceFloor, Grant


class FloorTests(unittest.TestCase):
    def test_same_owner_restarts_and_stale_terminal(self):
        f=VoiceFloor()
        a=f.begin("same",expected_chunks=1)
        self.assertEqual(f.audio(a,0,b"\0\0"),"accepted")
        b=f.begin("same",expected_chunks=1)
        self.assertNotEqual(a.generation,b.generation)
        self.assertEqual(f.finish(a,1),"stale_or_unknown_generation")
        self.assertEqual(f.audio(b,0,b"\0\0"),"accepted")
        self.assertEqual(f.finish(b,1),"accepted")
        self.assertEqual(f.receipt()["sha256"],hashlib.sha256(b"\0\0").hexdigest())

    def test_permutation_and_duplicate_controls(self):
        for order in itertools.permutations(range(3)):
            f=VoiceFloor();g=f.begin("agent",expected_chunks=3);expected=0;accepted=[]
            for seq in (*order,0,1,2):
                data=bytes([seq,0])
                result=f.audio(g,seq,data)
                if seq==expected: self.assertEqual(result,"accepted");accepted.append(data);expected+=1
                else: self.assertEqual(result,"gap" if seq>expected else "duplicate")
            self.assertEqual(expected,3)
            self.assertEqual(f.finish(g,3),"accepted")
            self.assertEqual(f.receipt()["sha256"],hashlib.sha256(b"".join(accepted)).hexdigest())

    def test_invalid_chunk_unknown_count_and_no_state_change(self):
        f=VoiceFloor(max_chunk_bytes=4);g=f.begin("agent",expected_chunks=1)
        before=f.receipt()
        for seq,pcm,why in [(True,b"00","invalid_sequence"),(0,b"0","invalid_pcm16"),
                            (0,b"000000","invalid_pcm16"),(0,b"","invalid_pcm16")]:
            self.assertEqual(f.audio(g,seq,pcm),why)
            self.assertEqual(f.receipt(),before)
        self.assertEqual(f.audio(Grant(True,"agent"),0,b"00"),"invalid_grant")
        self.assertEqual(f.finish(g,0),"incomplete")
        self.assertEqual(f.audio(g,0,b"00"),"accepted")
        self.assertEqual(f.audio(g,1,b"00"),"excess")
        self.assertEqual(f.finish(g,1),"accepted")
        unknown=f.begin("agent")
        self.assertEqual(f.finish(unknown,0),"accepted")
        self.assertIsNone(f.receipt()["declared_expected_chunks"])
