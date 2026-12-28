"""Bounded FIFO synthesis admission for finite ordered byte streams.

Application prototype, not a patch to any SDK. The factory must be
cooperative on cancellation and produce chunks no larger than max_bytes.
"""
import asyncio
from contextlib import aclosing
from collections import deque


async def ordered_audio(segments, synthesize, *, window=3, queue_chunks=2,
                        max_bytes=65536, observer=None):
    if not (type(window) is type(queue_chunks) is type(max_bytes) is int
            and 1<=window<=64 and 1<=queue_chunks<=64 and 1<=max_bytes<=1048576):
        raise ValueError("bounded admission parameters")
    remaining=iter(segments)
    active=deque()
    end=object()

    async def feed(segment, queue):
        try:
            async with aclosing(synthesize(segment)) as source:
                async for chunk in source:
                    if type(chunk) is not bytes or not 0<len(chunk)<=max_bytes:
                        raise ValueError("invalid synthesis chunk")
                    await queue.put(chunk)
            await queue.put(end)
        except Exception as exc:
            await queue.put(exc)

    def admit():
        try: segment=next(remaining)
        except StopIteration: return False
        queue=asyncio.Queue(maxsize=queue_chunks)
        active.append((queue,asyncio.create_task(feed(segment,queue))))
        return True

    try:
        for _ in range(window):
            if not admit(): break
        while active:
            queue,task=active[0]
            item=await queue.get()
            if observer is not None:
                observer(len(active),sum(q.qsize() for q,_ in active))
            if item is end:
                await task
                active.popleft()
                admit()
            elif isinstance(item,Exception):
                raise item
            else:
                yield item
    finally:
        tasks=[task for _,task in active]
        for task in tasks:
            if not task.done(): task.cancel()
        if tasks: await asyncio.gather(*tasks,return_exceptions=True)
