import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT=Path(__file__).resolve().parent
PIN="3181a0bbb98a82cdf7df6b1722b99d83951f3806e7f78b3db72c4d2c9b78f231"
KIT="aa77cb51f823c0f8e62af9df0e9accd8fe1acae1814f5df8faa192aec08faded"

class StemKitTests(unittest.TestCase):
    def test_downloaded_source_and_four_receipts(self):
        path=ROOT/"examples"/"stem-delivery-kit.zip"
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),KIT)
        with tempfile.TemporaryDirectory() as d, zipfile.ZipFile(path) as z:
            for name in ("wave_stem_pack.py","wave_channel_roster.py"):
                self.assertEqual(z.read(name),(ROOT/name).read_bytes())
            for name in ("source.wav","approval.json","wave_stem_pack.py","wave_channel_roster.py","correct.zip","swapped.zip","omitted.zip","changed-manifest.zip"):
                (Path(d)/name).write_bytes(z.read(name))
            for name,expected in (("correct",0),("swapped",2),("omitted",2),("changed-manifest",2)):
                r=subprocess.run([sys.executable,"-S","-B","wave_stem_pack.py","verify","source.wav","approval.json",name+".zip","--approval-sha256",PIN],cwd=d,capture_output=True,text=True,timeout=10)
                self.assertEqual(r.returncode,expected,r.stdout+r.stderr)
