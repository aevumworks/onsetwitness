import asyncio
import hashlib
import random
import unittest
from pcm_delivery_queue import PCMDeliveryQueue,Reservation

class QueueTests(unittest.TestCase):
    def test_finish_then_drain(self):
        q=PCMDeliveryQueue(2);g=q.begin("A",1,48000,expected_frames=2)
        self.assertEqual(q.enqueue(g,0,b"\x01\x00\x02\x00"),"accepted")
        self.assertEqual(q.finish(g,1),"accepted")
        r=q.reserve();self.assertEqual(q.commit(r),("committed",b"\x01\x00\x02\x00"))
        self.assertEqual(q.commit(r),("stale_or_unknown",b""))
        self.assertEqual(q.receipt()["committed_frames"],2)

    def test_backpressure_no_mutation(self):
        q=PCMDeliveryQueue(1);g=q.begin("A",1,48000)
        self.assertEqual(q.enqueue(g,0,b"\x01\x00\x02"),"accepted")
        r=q.reserve();before=q.receipt(),q.floor.receipt()
        self.assertEqual(q.enqueue(g,1,b"\x00"),"backpressure")
        self.assertEqual(before,(q.receipt(),q.floor.receipt()))
        self.assertIsNone(q.reserve());self.assertEqual(q.commit(r)[0],"committed")
        self.assertEqual(q.enqueue(g,1,b"\x00"),"accepted")
        self.assertEqual(q.commit(q.reserve()),("committed",b"\x02\x00"))

    def test_cancel_reserved_async(self):
        async def scenario():
            q=PCMDeliveryQueue(4);old=q.begin("A",1,48000)
            q.enqueue(old,0,b"\x01\x00\x02\x00")
            took=asyncio.Event();resume=asyncio.Event()
            async def delayed():
                r=q.reserve();took.set();await resume.wait()
                return q.commit(r)
            task=asyncio.create_task(delayed());await took.wait()
            self.assertEqual(q.cancel(old),"accepted");self.assertEqual(q.receipt()["dropped_frames"],2)
            new=q.begin("A",1,48000);q.enqueue(new,0,b"\x03\x00")
            new_r=q.reserve();resume.set()
            self.assertEqual(await task,("stale_or_unknown",b""))
            self.assertEqual(q.commit(new_r),("committed",b"\x03\x00"))
            self.assertEqual(q.receipt()["committed_frames"],1)
        asyncio.run(scenario())

    def test_seeded_fragment_paths(self):
        for seed in range(120):
            rng=random.Random(seed);channels=rng.randrange(1,5);width=2*channels
            raw=bytes(rng.randrange(256) for _ in range(17*width))
            q=PCMDeliveryQueue(32);g=q.begin("A",channels,48000,expected_frames=17)
            result=[];position=seq=0
            while position<len(raw):
                end=min(len(raw),position+rng.randrange(1,21))
                self.assertEqual(q.enqueue(g,seq,raw[position:end]),"accepted")
                seq+=1;position=end
                if rng.random()<0.5:
                    r=q.reserve()
                    if r:result.append(q.commit(r)[1])
            self.assertEqual(q.finish(g,seq),"accepted")
            while (r:=q.reserve()) is not None:result.append(q.commit(r)[1])
            self.assertEqual(b"".join(result),raw)
            self.assertEqual(q.receipt()["committed_sha256"],hashlib.sha256(raw).hexdigest())
            self.assertEqual(q.receipt()["committed_frames"],17)

    def test_invalid_replacement(self):
        q=PCMDeliveryQueue();g=q.begin("A",1,48000);q.enqueue(g,0,b"\x01\x00")
        with self.assertRaises(ValueError):q.begin("",1,48000)
        self.assertEqual(q.commit(q.reserve()),("committed",b"\x01\x00"))
