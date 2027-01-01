from fractions import Fraction
from pathlib import Path
import random
import json
import subprocess
import sys
import struct
import tempfile
import unittest
import wave

from onset import audit, audit_wav, read_wav


def write(path,values):
    with wave.open(str(path),"wb") as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(48000)
        w.writeframes(struct.pack("<"+"h"*len(values),*values))


class BoundedWavAuditTests(unittest.TestCase):
    def test_native_wav_extent_and_absolute_witnesses(self):
        rng=random.Random(927)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"diagnostic.wav"
            samples=[rng.randrange(-32768,32768) for _ in range(128)]
            write(path,samples)
            before=path.read_bytes()
            rate,data=read_wav(path)
            for first in (0,1,31,127):
                for window in (1,3,11):
                    if first+window>len(data):continue
                    last=min(first+7,len(data)-window)
                    for threshold in (Fraction(0),Fraction(1,3),Fraction(1)):
                        self.assertEqual(audit_wav(path,window,first,last,threshold),
                                         (rate,audit(data,window,first,last,threshold)))
            self.assertEqual(path.read_bytes(),before)

    def test_ties_and_invalid_extent(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"diagnostic.wav";write(path,[0]*100)
            _,r=audit_wav(path,5,23,40,0)
            self.assertEqual((r["min_start"],r["max_start"]),(23,23))
            for args in ((0,0,1,0),(3,98,99,0),(1,-1,1,0),(1,2,1,0),(1,1,1,"2")):
                with self.assertRaises(ValueError):audit_wav(path,*args)
            path.write_bytes(path.read_bytes()[:-1])
            with self.assertRaises(ValueError):audit_wav(path,1,0,0,0)

    def test_cli_absolute_witness_and_read_only(self):
        from onset import dbfs
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"diagnostic.wav";write(path,list(range(100)))
            before=path.read_bytes()
            rate,s=read_wav(path);want=audit(s,3,21,34,0)
            want.update(sample_rate=rate,window_samples=3,min_dbfs=dbfs(want["min_power"]),max_dbfs=dbfs(want["max_power"]))
            got=subprocess.check_output([sys.executable,"-S","-B","onset.py",str(path),
                "--window-samples","3","--start-min","21","--start-max","34","--threshold-power","0"])
            self.assertEqual(json.loads(got),json.loads(json.dumps(want,default=str)))
            self.assertEqual(path.read_bytes(),before)
