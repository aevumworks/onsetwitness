import asyncio
import unittest
from ordered_audio_window import ordered_audio

class WindowTests(unittest.IsolatedAsyncioTestCase):
    async def test_order_and_bounded_admission(self):
        seen=[];calls=[]
        async def generate(i):
            calls.append(i)
            if i%2==0: await asyncio.sleep(0)
            for j in range(5): yield bytes([i,j])
        async with asyncio.timeout(2) if hasattr(asyncio,'timeout') else _noop():
            result=[x async for x in ordered_audio(range(18),generate,window=3,queue_chunks=2,
                observer=lambda a,q:seen.append((a,q)))]
        self.assertEqual(result,[bytes([i,j]) for i in range(18) for j in range(5)])
        self.assertEqual(calls,list(range(18)))
        self.assertTrue(all(a<=3 and q<=6 for a,q in seen))

    async def test_close_and_failure(self):
        live=set();started=[]
        async def generate(i):
            started.append(i);live.add(i)
            try:
                for j in range(10): yield bytes([i,j])
            finally: live.remove(i)
        stream=ordered_audio(range(100),generate,window=2,queue_chunks=1)
        self.assertEqual(await anext(stream),b"\0\0")
        await stream.aclose()
        self.assertEqual(live,set());self.assertLessEqual(len(started),2)
        async def failure(i):
            if i==1: raise RuntimeError("fixture")
            yield bytes([i])
        with self.assertRaisesRegex(RuntimeError,"fixture"):
            async for _ in ordered_audio(range(5),failure): pass

    async def test_empty_and_oversized_chunks(self):
        async def generate(i):yield b"123"
        self.assertEqual([x async for x in ordered_audio([],generate)],[])
        with self.assertRaises(ValueError):
            async for _ in ordered_audio([0],generate,max_bytes=2): pass
        with self.assertRaises(ValueError):
            async for _ in ordered_audio([0],generate,window=0): pass

class _noop:
    async def __aenter__(self):return self
    async def __aexit__(self,*args):pass
