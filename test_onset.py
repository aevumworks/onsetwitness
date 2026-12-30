"""Direct-sum reference checks, independent of the rolling window code."""
from fractions import Fraction
from pathlib import Path
from random import Random
import struct
from tempfile import TemporaryDirectory
import unittest

from onset import audit, compare, dbfs, read_wav, powers


def reference(samples, window, lo, hi):
    # Normalize each sample before squaring; do not reuse window state.
    return {
        i: sum(Fraction(x, 32768) ** 2 for x in samples[i:i + window]) / window
        for i in range(lo, hi + 1)
    }


class PowerTests(unittest.TestCase):
    def test_exhaustive_start_ranges(self):
        rng = Random(1050)
        for n in range(1, 10):
            samples = [rng.randint(-32768, 32767) for _ in range(n)]
            for width in range(1, n + 1):
                for lo in range(n - width + 1):
                    for hi in range(lo, n - width + 1):
                        expected = reference(samples, width, lo, hi)
                        threshold = Fraction(1, 3)
                        with self.subTest(n=n, width=width, lo=lo, hi=hi):
                            got = audit(samples, width, lo, hi, threshold)
                            self.assertEqual(got["starts"], len(expected))
                            for name, extreme in (("min", min), ("max", max)):
                                start = extreme(expected, key=expected.get)
                                self.assertEqual(got[name + "_start"], start)
                                self.assertIsInstance(got[name + "_power"], Fraction)
                                self.assertEqual(got[name + "_power"], expected[start])
                            passes = [v >= threshold for v in expected.values()]
                            label = ("all_at_or_above" if all(passes)
                                     else "alignment_sensitive" if any(passes)
                                     else "all_below")
                            self.assertEqual(got["classification"], label)

    def test_stream_api_retains_exact_fraction_and_order(self):
        samples=[32767,-32768,3,-3,0,0,16384]
        for width in range(1,len(samples)+1):
            expected=reference(samples,width,0,len(samples)-width)
            self.assertEqual(list(powers(samples,width,0,len(samples)-width)),list(expected.items()))
        for invalid in ([32768],[True],[]):
            with self.assertRaises(ValueError):
                list(powers(invalid,1,0,0))

    def test_dbfs_is_display_only(self):
        self.assertIsNone(dbfs(Fraction(0)))
        self.assertEqual(dbfs(Fraction(1)), 0)
        self.assertAlmostEqual(dbfs(Fraction(1, 2)), -3.0103, places=5)

    def test_silence_and_ties(self):
        for threshold, label in (("0", "all_at_or_above"), ("1/2", "all_below")):
            r = audit([0] * 6, 2, 1, 4, threshold)
            self.assertEqual((r["min_start"], r["max_start"]), (1, 1))
            self.assertEqual((r["min_power"], r["max_power"]), (0, 0))
            self.assertEqual(r["classification"], label)

    def test_signed_full_scale_and_inclusive_threshold(self):
        r = audit([32767, -32768], 1, 0, 1, "1")
        self.assertEqual(r["min_power"], Fraction(32767, 32768) ** 2)
        self.assertEqual(r["max_power"], 1)
        self.assertEqual(r["classification"], "alignment_sensitive")
        r = audit([-16384, 16384, -32768], 2, 0, 1, "1/4")
        self.assertEqual(r["classification"], "all_at_or_above")
        self.assertEqual(r["min_power"], Fraction(1, 4))

    def test_exact_comparison_beyond_float_resolution(self):
        above = Fraction(1, 4) + Fraction(1, 2 ** 80)
        self.assertEqual(audit([16384], 1, 0, 0, above)["classification"], "all_below")

    def test_reject_invalid_ranges_and_samples(self):
        for args in [(0, 0, 0), (1, -1, 1), (2, 0, 2), (1, 2, 1),
                     (2.0, 0, 0), (1, False, 0), (1, 0, 1.5)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                audit([1, 2, 3], *args, "1/4")
        for samples in ([], [32768], [-32769], [True], [1.5]):
            with self.subTest(samples=samples), self.assertRaises(ValueError):
                audit(samples, 1, 0, 0, "1/4")

    def test_reject_invalid_thresholds(self):
        for value in ("-1/4", "3/2", "NaN", 0.25, True, "1/0"):
            with self.subTest(value=value), self.assertRaises((ValueError, ZeroDivisionError)):
                audit([0], 1, 0, 0, value)


class ComparisonTests(unittest.TestCase):
    def test_same_clips_different_offset_assumptions(self):
        args = ([8192, 16384], [16384, 24576], 1, 0, 1, 0, 1)
        shared = compare(*args, "shared_offset")
        independent = compare(*args, "independent_offsets")
        self.assertEqual(shared["min_b_minus_a"], Fraction(3, 16))
        self.assertEqual(shared["max_b_minus_a"], Fraction(5, 16))
        self.assertEqual(independent["min_b_minus_a"], 0)
        self.assertEqual(independent["max_b_minus_a"], Fraction(1, 2))

    def test_brute_force_pair_witnesses(self):
        rng = Random(1051)
        # Repeated magnitudes force ties; the two origins need not coincide.
        for trial in range(80):
            a, b = [rng.choices([-32768, -1, 0, 1, 32767], k=9) for _ in range(2)]
            width = rng.randint(1, 4)
            left = reference(a, width, 1, 5)
            for model, end in (("shared_offset", 4), ("independent_offsets", 5)):
                right = reference(b, width, 0, end)
                pairs = {
                    (i, j): right[j] - left[i] for i in left for j in right
                    if model == "independent_offsets" or i - 1 == j
                }
                with self.subTest(trial=trial, model=model):
                    got = compare(a, b, width, 1, 5, 0, end, model)
                    for name, extreme in (("min", min), ("max", max)):
                        pair = extreme(pairs, key=pairs.get)
                        self.assertEqual(got[name + "_starts"], list(pair))
                        self.assertEqual(got[name + "_b_minus_a"], pairs[pair])

    def test_reject_mismatched_shared_ranges_and_unknown_models(self):
        for model in ("shared_offset", "unknown"):
            with self.subTest(model=model), self.assertRaises(ValueError):
                compare([1], [1, 2], 1, 0, 0, 0, 1, model)


def pcm_wav(raw, channels=1, bits=16):
    block = channels * bits // 8
    return struct.pack(
        "<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(raw), b"WAVE", b"fmt ", 16,
        1, channels, 44100, 44100 * block, block, bits, b"data", len(raw),
    ) + raw


class WaveTests(unittest.TestCase):
    def read(self, data):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "short.wav"
            path.write_bytes(data)
            return read_wav(path)

    def test_signed_little_endian(self):
        rate, samples = self.read(pcm_wav(bytes.fromhex("0080 ffff 0000 0100 ff7f")))
        self.assertEqual(rate, 44100)
        self.assertEqual(list(samples), [-32768, -1, 0, 1, 32767])

    def test_reject_incomplete_and_unsupported(self):
        raw = bytes(8)
        cases = {
            "short header": b"RIFF",
            "missing frame": pcm_wav(raw)[:-2],
            "partial frame": pcm_wav(raw)[:-1],
            "empty": pcm_wav(b""),
            "stereo": pcm_wav(raw, channels=2),
            "eight bit": pcm_wav(raw, bits=8),
        }
        for label, data in cases.items():
            with self.subTest(label=label), self.assertRaises(ValueError):
                self.read(data)


if __name__ == "__main__":
    unittest.main()
