from __future__ import annotations

import math
import struct
import time
from collections import Counter
from dataclasses import dataclass, field

LAB = "lab"
ASCII = "ascii"
MAGIC = b"LZW1"


# --------------------------------------------------------------------------
# Data classes that hold the results of each stage
# --------------------------------------------------------------------------
@dataclass
class EncodeStep:
    step: int
    w: str          # longest match found in the dictionary
    k: str          # next symbol ("" at end of input)
    output: int     # code sent for w
    added_code: int | None   # new dictionary code (None if nothing added)
    added_phrase: str | None


@dataclass
class DecodeStep:
    step: int
    code: int
    output: str
    added_code: int | None
    added_phrase: str | None
    note: str


@dataclass
class EncodeResult:
    codes: list[int]
    steps: list[EncodeStep]
    initial_dict: dict[int, str]       # code -> phrase at the start
    final_dict: dict[int, str]         # code -> phrase at the end
    alphabet: str                      # symbols of the initial dictionary (lab mode)
    mode: str
    max_bits: int
    code_width: int                    # bits per code in the output stream
    seconds: float = 0.0


@dataclass
class DecodeResult:
    text: str
    steps: list[DecodeStep]
    final_dict: dict[int, str]
    seconds: float = 0.0


@dataclass
class Metrics:
    n_symbols: int
    original_bits: int
    fixed_bits: int           # fixed-length code using only the alphabet (ceil log2 |alphabet|)
    n_codes: int
    code_width: int
    compressed_bits: int
    ratio: float
    space_saving: float       # percent
    bits_per_symbol: float
    entropy: float            # bits/symbol, Lab 06 formula
    entropy_bits: float       # n * H  (lower bound for a symbol-by-symbol code)
    dict_initial: int
    dict_final: int
    dict_learned: int
    longest_phrase: str
    encode_ms: float
    decode_ms: float
    lossless: bool
    extra: dict = field(default_factory=dict)


# --------------------------------------------------------------------------
# Dictionary initialisation
# --------------------------------------------------------------------------
def initial_dictionary(text: str, mode: str) -> tuple[dict[str, int], str]:
    """Return (phrase -> code, alphabet string)."""
    if mode == ASCII:
        bad = sorted({c for c in text if ord(c) > 255})
        if bad:
            raise ValueError(
                "ASCII mode only supports characters with code 0-255.\n"
                f"Unsupported: {''.join(bad[:10])}\nUse the 'Lab' dictionary mode instead."
            )
        return {chr(i): i for i in range(256)}, "".join(chr(i) for i in range(256))
    alphabet = "".join(sorted(set(text)))
    return {ch: i + 1 for i, ch in enumerate(alphabet)}, alphabet


def _start_dict_for_decoder(alphabet: str, mode: str) -> dict[int, str]:
    if mode == ASCII:
        return {i: chr(i) for i in range(256)}
    return {i + 1: ch for i, ch in enumerate(alphabet)}


def _limit(max_bits: int) -> int:
    """Largest number of entries allowed (codes 0 .. 2^bits - 1)."""
    return 1 << max_bits


# --------------------------------------------------------------------------
# Encoder
# --------------------------------------------------------------------------
def lzw_encode(text: str, mode: str = LAB, max_bits: int = 12) -> EncodeResult:
    """
    LZW encoding exactly as in Lab 08:
      1. w = longest match already in the dictionary
      2. output code(w)
      3. add w + next symbol as a new entry
      4. continue from that next symbol
    """
    t0 = time.perf_counter()
    dictionary, alphabet = initial_dictionary(text, mode)
    initial = {c: p for p, c in dictionary.items()}
    next_code = max(dictionary.values()) + 1
    limit = _limit(max_bits)

    codes: list[int] = []
    steps: list[EncodeStep] = []

    w = ""
    i = 0
    n = len(text)
    while i < n:
        # grow w while w + next char is still in the dictionary
        w = text[i]
        i += 1
        while i < n and (w + text[i]) in dictionary:
            w += text[i]
            i += 1
        k = text[i] if i < n else ""
        codes.append(dictionary[w])

        added_code = added_phrase = None
        if k and next_code < limit:          # dictionary not full -> learn new phrase
            added_code, added_phrase = next_code, w + k
            dictionary[added_phrase] = added_code
            next_code += 1
        steps.append(EncodeStep(len(steps) + 1, w, k, dictionary[w], added_code, added_phrase))

    final = {c: p for p, c in dictionary.items()}
    width = code_width(final)
    return EncodeResult(codes, steps, initial, final, alphabet, mode, max_bits, width,
                        time.perf_counter() - t0)


def code_width(dictionary: dict[int, str]) -> int:
    """Fixed number of bits needed for the largest code (Lab 08: 5 entries -> 3 bits)."""
    if not dictionary:
        return 1
    return max(1, max(dictionary).bit_length())


# --------------------------------------------------------------------------
# Decoder
# --------------------------------------------------------------------------
def lzw_decode(codes: list[int], alphabet: str, mode: str = LAB, max_bits: int = 12) -> DecodeResult:
    """
    LZW decoding exactly as in Lab 08:
      * start from the same dictionary as the encoder
      * each code outputs its phrase, then adds  prev + first symbol of this phrase
      * a code NOT yet in the dictionary means  prev + first symbol of prev
    """
    t0 = time.perf_counter()
    dictionary = _start_dict_for_decoder(alphabet, mode)
    next_code = max(dictionary) + 1 if dictionary else 1
    limit = _limit(max_bits)

    steps: list[DecodeStep] = []
    out: list[str] = []
    prev = ""
    for code in codes:
        if code in dictionary:
            entry = dictionary[code]
            note = "in dictionary" if prev else "first code"
        elif code == next_code and prev:
            entry = prev + prev[0]
            note = "not in dictionary yet: prev + its first symbol"
        else:
            raise ValueError(f"Corrupt stream: bad code {code}")
        out.append(entry)

        added_code = added_phrase = None
        if prev and next_code < limit:
            added_code, added_phrase = next_code, prev + entry[0]
            dictionary[added_code] = added_phrase
            next_code += 1
            if note == "in dictionary":
                note = f"prev '{prev}' + first of '{entry}'"
        steps.append(DecodeStep(len(steps) + 1, code, entry, added_code, added_phrase, note))
        prev = entry

    return DecodeResult("".join(out), steps, dictionary, time.perf_counter() - t0)


# --------------------------------------------------------------------------
# Bit packing (fixed-width codes) - done by hand
# --------------------------------------------------------------------------
def codes_to_bitstring(codes: list[int], width: int) -> str:
    return "".join(format(c, f"0{width}b") for c in codes)


def pack_codes(codes: list[int], width: int) -> bytes:
    buf = bytearray()
    acc = 0
    nbits = 0
    for c in codes:
        acc = (acc << width) | c
        nbits += width
        while nbits >= 8:
            nbits -= 8
            buf.append((acc >> nbits) & 0xFF)
        acc &= (1 << nbits) - 1
    if nbits:
        buf.append((acc << (8 - nbits)) & 0xFF)   # pad last byte with zeros
    return bytes(buf)


def unpack_codes(data: bytes, width: int, count: int) -> list[int]:
    codes = []
    acc = 0
    nbits = 0
    mask = (1 << width) - 1
    for byte in data:
        acc = (acc << 8) | byte
        nbits += 8
        while nbits >= width and len(codes) < count:
            nbits -= width
            codes.append((acc >> nbits) & mask)
        acc &= (1 << nbits) - 1
    if len(codes) != count:
        raise ValueError("Corrupt file: not enough data")
    return codes


# --------------------------------------------------------------------------
# .lzw file format
#   MAGIC 'LZW1' | mode (1 byte) | width (1) | max_bits (1) | n_codes (4)
#   | alphabet length (4) | alphabet UTF-8 | packed codes
# --------------------------------------------------------------------------
def to_file_bytes(enc: EncodeResult) -> bytes:
    alpha = enc.alphabet.encode("utf-8") if enc.mode == LAB else b""
    header = MAGIC + struct.pack(">BBBII", 0 if enc.mode == LAB else 1,
                                 enc.code_width, enc.max_bits, len(enc.codes), len(alpha))
    return header + alpha + pack_codes(enc.codes, enc.code_width)


def from_file_bytes(data: bytes) -> tuple[list[int], str, str, int, int]:
    """Return (codes, alphabet, mode, max_bits, width)."""
    if data[:4] != MAGIC:
        raise ValueError("Not an LZW1 file")
    mode_b, width, max_bits, n_codes, alen = struct.unpack(">BBBII", data[4:15])
    alphabet = data[15:15 + alen].decode("utf-8")
    payload = data[15 + alen:]
    mode = LAB if mode_b == 0 else ASCII
    return unpack_codes(payload, width, n_codes), alphabet, mode, max_bits, width


# --------------------------------------------------------------------------
# Metrics (Lab 06 + Lab 08)
# --------------------------------------------------------------------------
def entropy(text: str) -> float:
    """H = - sum p(x) log2 p(x)   (bits per symbol)"""
    n = len(text)
    if n == 0:
        return 0.0
    return -sum((c / n) * math.log2(c / n) for c in Counter(text).values())


def compute_metrics(text: str, enc: EncodeResult, dec: DecodeResult) -> Metrics:
    n = len(text)
    original_bits = n * 8                                   # ASCII, 8 bits per symbol
    alpha_size = len(set(text))
    fixed_bits = n * max(1, math.ceil(math.log2(alpha_size))) if alpha_size > 1 else n
    compressed_bits = len(enc.codes) * enc.code_width
    ratio = original_bits / compressed_bits if compressed_bits else 0.0
    saving = (1 - compressed_bits / original_bits) * 100 if original_bits else 0.0
    H = entropy(text)
    learned = len(enc.final_dict) - len(enc.initial_dict)
    longest = max((s.w for s in enc.steps), key=len, default="")
    return Metrics(
        n_symbols=n,
        original_bits=original_bits,
        fixed_bits=fixed_bits,
        n_codes=len(enc.codes),
        code_width=enc.code_width,
        compressed_bits=compressed_bits,
        ratio=ratio,
        space_saving=saving,
        bits_per_symbol=compressed_bits / n if n else 0.0,
        entropy=H,
        entropy_bits=H * n,
        dict_initial=len(enc.initial_dict),
        dict_final=len(enc.final_dict),
        dict_learned=learned,
        longest_phrase=longest,
        encode_ms=enc.seconds * 1000,
        decode_ms=dec.seconds * 1000,
        lossless=(dec.text == text),
    )


def ratio_curve(text: str, mode: str, max_bits: int, points: int = 30) -> list[tuple[int, float]]:
    """Compression ratio for growing prefixes of the text (shows LZW 'learning')."""
    n = len(text)
    if n < 2:
        return []
    out = []
    for j in range(1, points + 1):
        m = max(1, round(n * j / points))
        e = lzw_encode(text[:m], mode, max_bits)
        bits = len(e.codes) * e.code_width
        out.append((m, (m * 8) / bits if bits else 0))
    return out


def metrics_report(text: str, enc: EncodeResult, m: Metrics) -> str:
    lines = [
        "LZW Dictionary Compression Simulator - Report",
        "=" * 46,
        f"Dictionary mode     : {'Lab (message symbols, codes from 1)' if enc.mode == LAB else 'ASCII (256 entries)'}",
        f"Max code size       : {enc.max_bits} bits ({1 << enc.max_bits} entries)",
        "",
        f"Input symbols       : {m.n_symbols}",
        f"Original size       : {m.n_symbols} x 8 bits = {m.original_bits} bits",
        f"Output codes        : {m.n_codes}",
        f"Code width          : {m.code_width} bits",
        f"Compressed size     : {m.n_codes} x {m.code_width} bits = {m.compressed_bits} bits",
        f"Compression ratio   : {m.original_bits} / {m.compressed_bits} = {m.ratio:.2f} : 1",
        f"Space saving        : {m.space_saving:.1f} %",
        f"Bits per symbol     : {m.bits_per_symbol:.3f}",
        f"Entropy H           : {m.entropy:.3f} bits/symbol (n*H = {m.entropy_bits:.1f} bits)",
        f"Fixed-length code   : {m.fixed_bits} bits",
        "",
        f"Dictionary          : {m.dict_initial} initial + {m.dict_learned} learned = {m.dict_final}",
        f"Longest phrase sent : '{m.longest_phrase}'",
        f"Encode time         : {m.encode_ms:.3f} ms",
        f"Decode time         : {m.decode_ms:.3f} ms",
        f"Lossless            : {'YES - decoded text equals the original' if m.lossless else 'NO'}",
        "",
        "Output codes:",
        " ".join(map(str, enc.codes[:500])) + (" ..." if len(enc.codes) > 500 else ""),
    ]
    return "\n".join(lines)
