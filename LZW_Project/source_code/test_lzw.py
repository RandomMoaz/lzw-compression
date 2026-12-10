"""Unit tests for lzw_core - run with:  python test_lzw.py"""
import random
import unittest

from lzw_core import (ASCII, LAB, compute_metrics, from_file_bytes, lzw_decode,
                      lzw_encode, pack_codes, to_file_bytes, unpack_codes)


class TestLabExamples(unittest.TestCase):
    def test_lab08_ababab(self):
        """Lab 08 slide 11: ABABABA -> 1 2 3 5, dictionary 3=AB 4=BA 5=ABA."""
        enc = lzw_encode("ABABABA", LAB)
        self.assertEqual(enc.codes, [1, 2, 3, 5])
        self.assertEqual(enc.final_dict, {1: "A", 2: "B", 3: "AB", 4: "BA", 5: "ABA"})
        self.assertEqual(enc.code_width, 3)

    def test_lab08_ratio(self):
        """Lab 08 slide 13: 56 bits -> 12 bits, ratio about 4.7 : 1."""
        text = "ABABABA"
        enc = lzw_encode(text, LAB)
        dec = lzw_decode(enc.codes, enc.alphabet, LAB)
        m = compute_metrics(text, enc, dec)
        self.assertEqual(m.original_bits, 56)
        self.assertEqual(m.compressed_bits, 12)
        self.assertAlmostEqual(m.ratio, 4.67, places=2)
        self.assertTrue(m.lossless)

    def test_lab08_decode_special_case(self):
        """Lab 08 slide 12: code 5 arrives before it is in the decoder dictionary."""
        dec = lzw_decode([1, 2, 3, 5], "AB", LAB)
        self.assertEqual(dec.text, "ABABABA")
        self.assertIn("not in dictionary", dec.steps[-1].note)

    def test_tobeornot_ascii(self):
        text = "TOBEORNOTTOBEORTOBEORNOT"
        enc = lzw_encode(text, ASCII)
        self.assertEqual(enc.codes[:9], [84, 79, 66, 69, 79, 82, 78, 79, 84])
        self.assertEqual(lzw_decode(enc.codes, enc.alphabet, ASCII).text, text)


class TestRoundTrip(unittest.TestCase):
    def test_random(self):
        rnd = random.Random(1)
        for _ in range(300):
            alpha = rnd.choice(["AB", "ABC", "abcdefgh ", "01"])
            text = "".join(rnd.choice(alpha) for _ in range(rnd.randint(1, 400)))
            for mode in (LAB, ASCII):
                for bits in (9, 12):
                    enc = lzw_encode(text, mode, bits)
                    self.assertEqual(lzw_decode(enc.codes, enc.alphabet, mode, bits).text, text)

    def test_small_dictionary_cap(self):
        """Dictionary fills up (2^4 = 16 entries) and stops learning; still lossless."""
        text = "ABCABCABCABCAAAABBBBCCCC" * 20
        enc = lzw_encode(text, LAB, 4)
        self.assertLessEqual(max(enc.final_dict), 15)
        self.assertEqual(lzw_decode(enc.codes, enc.alphabet, LAB, 4).text, text)

    def test_unicode_lab_mode(self):
        text = "مرحبا مرحبا مرحبا"
        enc = lzw_encode(text, LAB)
        self.assertEqual(lzw_decode(enc.codes, enc.alphabet, LAB).text, text)

    def test_ascii_rejects_unicode(self):
        with self.assertRaises(ValueError):
            lzw_encode("مرحبا", ASCII)

    def test_pack_unpack(self):
        codes = [1, 2, 3, 5, 7, 0, 6]
        self.assertEqual(unpack_codes(pack_codes(codes, 3), 3, len(codes)), codes)

    def test_file_roundtrip(self):
        for text, mode in [("ABABABA", LAB), ("hello hello hello world", ASCII)]:
            enc = lzw_encode(text, mode)
            codes, alpha, m, bits, _ = from_file_bytes(to_file_bytes(enc))
            self.assertEqual(lzw_decode(codes, alpha, m, bits).text, text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
