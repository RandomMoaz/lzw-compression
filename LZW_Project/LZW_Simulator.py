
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


# ======================================================================
#  GUI
# ======================================================================
import csv
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk



EXAMPLES = {
    "Lab 08: ABABABA": "ABABABA",
    "Lab 08: ABRACADABRA": "ABRACADABRA",
    "TOBEORNOTTOBEORTOBEORNOT": "TOBEORNOTTOBEORTOBEORNOT",
    "Image row (WWWWWBBBWW...)": "WWWWWBBBWWBBBBBWWWW" * 4,
    "Sentence": "the rain in spain stays mainly in the plain, the rain in spain",
    "Random-ish (hard to compress)": "q7Zp!xK2mW9#rT4vB8@nY1",
}

ACCENT = "#2563eb"
GOOD = "#15803d"
BAD = "#b91c1c"
MAX_ROWS = 5000          # rows shown in tables for very long inputs


def phrase_view(s: str) -> str:
    """Make spaces / control chars visible in tables."""
    return "".join("␣" if c == " " else "↵" if c == "\n" else "⇥" if c == "\t"
                   else f"\\x{ord(c):02x}" if ord(c) < 32 else c for c in s)


class LZWApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("LZW Dictionary Compression Simulator")
        self.geometry("1280x800")
        self.minsize(1050, 650)

        self.enc = self.dec = self.metrics = None
        self.text = ""
        self.sim_pos = 0           # how many encoding steps are revealed
        self.playing = False

        self._style()
        self._build()
        self.example_var.set("Lab 08: ABABABA")
        self.load_example()

    # ------------------------------------------------------------------ UI
    def _style(self):
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("Treeview", rowheight=24)
        st.configure("Treeview.Heading", font=("TkDefaultFont", 10, "bold"))
        st.configure("Accent.TButton", foreground="white", background=ACCENT, padding=(14, 6))
        st.map("Accent.TButton", background=[("active", "#1d4ed8")])
        st.configure("Title.TLabel", font=("TkDefaultFont", 15, "bold"))
        st.configure("Sub.TLabel", foreground="#555")
        st.configure("Big.TLabel", font=("TkDefaultFont", 18, "bold"), foreground=ACCENT)

    def _build(self):
        top = ttk.Frame(self, padding=(12, 8))
        top.pack(fill="x")
        ttk.Label(top, text="LZW Dictionary Compression Simulator", style="Title.TLabel").pack(side="left")
        ttk.Label(top, text="   Fundamentals of Multimedia · Project 10 · dictionary built step by step",
                  style="Sub.TLabel").pack(side="left")

        body = ttk.PanedWindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8, pady=(0, 4))
        body.add(self._build_left(body), weight=1)
        body.add(self._build_right(body), weight=3)

        self.status = tk.StringVar(value="Ready")
        ttk.Label(self, textvariable=self.status, relief="sunken", anchor="w",
                  padding=(8, 3)).pack(fill="x", side="bottom")

    def _build_left(self, parent):
        f = ttk.Frame(parent, padding=6)

        lf = ttk.LabelFrame(f, text=" 1. Input text ", padding=6)
        lf.pack(fill="both", expand=True)
        row = ttk.Frame(lf)
        row.pack(fill="x")
        self.example_var = tk.StringVar()
        cb = ttk.Combobox(row, textvariable=self.example_var, values=list(EXAMPLES),
                          state="readonly", width=20)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self.load_example())
        ttk.Button(row, text="Open text file…", command=self.open_text).pack(side="left", padx=4)
        ttk.Button(row, text="Clear", width=6, command=lambda: self.input.delete("1.0", "end")).pack(side="left")

        self.input = tk.Text(lf, wrap="word", height=10, width=40, font="TkFixedFont", undo=True)
        self.input.pack(fill="both", expand=True, pady=6)
        self.input_info = ttk.Label(lf, text="", style="Sub.TLabel")
        self.input_info.pack(anchor="w")
        self.input.bind("<KeyRelease>", lambda e: self._update_input_info())

        of = ttk.LabelFrame(f, text=" 2. Options ", padding=6)
        of.pack(fill="x", pady=6)
        self.mode_var = tk.StringVar(value=LAB)
        ttk.Radiobutton(of, text="Lab dictionary (message symbols, codes from 1)",
                        variable=self.mode_var, value=LAB).pack(anchor="w")
        ttk.Radiobutton(of, text="ASCII dictionary (256 entries, codes 0–255)",
                        variable=self.mode_var, value=ASCII).pack(anchor="w")
        r = ttk.Frame(of)
        r.pack(fill="x", pady=(6, 0))
        ttk.Label(r, text="Max code size (bits):").pack(side="left")
        self.bits_var = tk.IntVar(value=12)
        ttk.Spinbox(r, from_=4, to=16, textvariable=self.bits_var, width=5).pack(side="left", padx=6)
        self.bits_hint = ttk.Label(r, text="", style="Sub.TLabel")
        self.bits_hint.pack(side="left")
        self.bits_var.trace_add("write", lambda *a: self._bits_hint())
        self._bits_hint()

        af = ttk.LabelFrame(f, text=" 3. Run ", padding=6)
        af.pack(fill="x")
        ttk.Button(af, text="Compress  ▶", style="Accent.TButton",
                   command=self.compress).pack(fill="x")
        ttk.Button(af, text="Open .lzw file and decompress…",
                   command=self.open_lzw).pack(fill="x", pady=(6, 0))

        ef = ttk.LabelFrame(f, text=" 4. Save / export ", padding=6)
        ef.pack(fill="x", pady=6)
        g = ttk.Frame(ef)
        g.pack(fill="x")
        for i, (t, cmd) in enumerate([("Save compressed (.lzw)", self.save_lzw),
                                      ("Save decoded text", self.save_decoded),
                                      ("Export steps (CSV)", self.export_csv),
                                      ("Save report (.txt)", self.save_report)]):
            ttk.Button(g, text=t, command=cmd).grid(row=i // 2, column=i % 2, sticky="ew", padx=2, pady=2)
        g.columnconfigure((0, 1), weight=1)
        return f

    def _build_right(self, parent):
        self.nb = ttk.Notebook(parent)
        self.nb.add(self._tab_encode(), text="  Encoding steps  ")
        self.nb.add(self._tab_dict(), text="  Dictionary  ")
        self.nb.add(self._tab_decode(), text="  Decoding steps  ")
        self.nb.add(self._tab_compare(), text="  Compare & metrics  ")
        self.nb.add(self._tab_bits(), text="  Bit stream  ")
        return self.nb

    def _tree(self, parent, cols, widths, height=12):
        fr = ttk.Frame(parent)
        tv = ttk.Treeview(fr, columns=cols, show="headings", height=height)
        for c, w in zip(cols, widths):
            tv.heading(c, text=c)
            tv.column(c, width=w, anchor="center", stretch=True)
        sb = ttk.Scrollbar(fr, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        tv.tag_configure("current", background="#fde68a")
        tv.tag_configure("learned", background="#e0ecff")
        tv.tag_configure("special", background="#fee2e2")
        return fr, tv

    def _tab_encode(self):
        f = ttk.Frame(self.nb, padding=8)
        ctl = ttk.Frame(f)
        ctl.pack(fill="x")
        ttk.Button(ctl, text="⏮ Reset", command=self.sim_reset).pack(side="left")
        ttk.Button(ctl, text="Next step ▶", command=self.sim_next).pack(side="left", padx=4)
        self.play_btn = ttk.Button(ctl, text="⏵ Play", command=self.sim_play)
        self.play_btn.pack(side="left")
        ttk.Button(ctl, text="Show all ⏭", command=self.sim_all).pack(side="left", padx=4)
        ttk.Label(ctl, text="   Speed").pack(side="left")
        self.speed = tk.IntVar(value=700)
        ttk.Scale(ctl, from_=1500, to=80, variable=self.speed, length=140).pack(side="left", padx=4)
        self.step_lbl = ttk.Label(ctl, text="", style="Sub.TLabel")
        self.step_lbl.pack(side="right")

        ttk.Label(f, text="Input being read (grey = done, yellow = match w, blue = next symbol k):",
                  style="Sub.TLabel").pack(anchor="w", pady=(8, 2))
        self.track = tk.Text(f, height=3, wrap="char", font=("TkFixedFont", 14), relief="flat",
                             background="#f8fafc")
        self.track.pack(fill="x")
        self.track.tag_configure("done", foreground="#9ca3af")
        self.track.tag_configure("w", background="#fde68a")
        self.track.tag_configure("k", background="#bfdbfe")

        self.explain = tk.Text(f, height=4, wrap="word", relief="flat", background="#eef2ff",
                               font=("TkDefaultFont", 11), padx=8, pady=6)
        self.explain.pack(fill="x", pady=6)

        fr, self.enc_tree = self._tree(f, ("Step", "w (match)", "k (next)", "Output", "Add to dictionary"),
                                       (60, 200, 90, 80, 220))
        fr.pack(fill="both", expand=True)
        self.enc_out = ttk.Label(f, text="", font=("TkFixedFont", 11))
        self.enc_out.pack(anchor="w", pady=(6, 0))
        return f

    def _tab_dict(self):
        f = ttk.Frame(self.nb, padding=8)
        top = ttk.Frame(f)
        top.pack(fill="x")
        self.dict_lbl = ttk.Label(top, text="", font=("TkDefaultFont", 11, "bold"))
        self.dict_lbl.pack(side="left")
        self.hide_init = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="Hide initial entries", variable=self.hide_init,
                        command=self.refresh_dict).pack(side="right")
        ttk.Label(f, text="Follows the encoding simulation: blue rows are phrases learned while reading. "
                          "The decoder rebuilds this same dictionary on its own.",
                  style="Sub.TLabel", wraplength=760).pack(anchor="w", pady=4)
        fr, self.dict_tree = self._tree(f, ("Code", "Phrase", "Length", "Type", "Learned at step"),
                                        (80, 260, 80, 100, 120), height=20)
        fr.pack(fill="both", expand=True)
        return f

    def _tab_decode(self):
        f = ttk.Frame(self.nb, padding=8)
        ttk.Label(f, text="The decoder starts from the same initial dictionary and rebuilds it while reading codes. "
                          "Red rows: code not yet in the dictionary → prev + first symbol of prev.",
                  style="Sub.TLabel", wraplength=760).pack(anchor="w")
        fr, self.dec_tree = self._tree(f, ("Step", "Code", "Output", "Add to dictionary", "Note"),
                                       (60, 70, 160, 170, 320), height=16)
        fr.pack(fill="both", expand=True, pady=6)
        ttk.Label(f, text="Recovered text:").pack(anchor="w")
        self.dec_text = tk.Text(f, height=5, wrap="word", font="TkFixedFont", background="#f8fafc")
        self.dec_text.pack(fill="x")
        return f

    def _tab_compare(self):
        f = ttk.Frame(self.nb, padding=8)
        self.banner = tk.Label(f, text="", font=("TkDefaultFont", 12, "bold"), fg="white", pady=6)
        self.banner.pack(fill="x")

        mid = ttk.Frame(f)
        mid.pack(fill="both", expand=True, pady=6)
        # before / after texts
        ba = ttk.Frame(mid)
        ttk.Label(ba, text="Before (original)", font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        self.cmp_orig = tk.Text(ba, height=6, width=30, wrap="word", font="TkFixedFont", background="#f8fafc")
        self.cmp_orig.pack(fill="both", expand=True)
        ttk.Label(ba, text="After (compress → decompress)", font=("TkDefaultFont", 10, "bold")).pack(anchor="w", pady=(6, 0))
        self.cmp_dec = tk.Text(ba, height=6, width=30, wrap="word", font="TkFixedFont", background="#f8fafc")
        self.cmp_dec.pack(fill="both", expand=True)

        # metric cards
        mf = ttk.LabelFrame(mid, text=" Performance metrics ", padding=8)
        mf.pack(side="right", fill="y", padx=(8, 0))
        ba.pack(side="left", fill="both", expand=True)
        self.ratio_lbl = ttk.Label(mf, text="–", style="Big.TLabel")
        self.ratio_lbl.grid(row=0, column=0, columnspan=2, sticky="w")
        self.metric_vars = {}
        names = ["Input symbols", "Original size", "Compressed size", "Space saving",
                 "Bits / symbol", "Entropy H", "Code width", "Dictionary",
                 "Longest phrase", ".lzw file size", "Encode time", "Decode time"]
        for i, n in enumerate(names, start=1):
            ttk.Label(mf, text=n + ":", style="Sub.TLabel").grid(row=i, column=0, sticky="w", pady=1)
            v = tk.StringVar(value="–")
            ttk.Label(mf, textvariable=v).grid(row=i, column=1, sticky="w", padx=(8, 0))
            self.metric_vars[n] = v

        charts = ttk.Frame(f)
        charts.pack(fill="both", expand=True)
        self.bar_canvas = tk.Canvas(charts, height=210, background="white", highlightthickness=1,
                                    highlightbackground="#ddd")
        self.bar_canvas.pack(side="left", fill="both", expand=True)
        self.curve_canvas = tk.Canvas(charts, height=210, background="white", highlightthickness=1,
                                      highlightbackground="#ddd")
        self.curve_canvas.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self.bar_canvas.bind("<Configure>", lambda e: self.draw_bars())
        self.curve_canvas.bind("<Configure>", lambda e: self.draw_curve())
        self.curve = []
        return f

    def _tab_bits(self):
        f = ttk.Frame(self.nb, padding=8)
        self.bits_info = ttk.Label(f, text="", font=("TkDefaultFont", 11, "bold"))
        self.bits_info.pack(anchor="w")
        for title, attr in [("Output codes (decimal)", "codes_txt"),
                            ("Codes as fixed-width binary (one group per code)", "bin_txt"),
                            ("Packed bytes written to the .lzw file (hex, after the header)", "hex_txt")]:
            ttk.Label(f, text=title, style="Sub.TLabel").pack(anchor="w", pady=(8, 2))
            t = tk.Text(f, height=6, wrap="word", font="TkFixedFont", background="#f8fafc")
            t.pack(fill="both", expand=True)
            setattr(self, attr, t)
        return f

    # ------------------------------------------------------------ helpers
    def _bits_hint(self):
        try:
            b = int(self.bits_var.get())
            self.bits_hint.config(text=f"→ up to {1 << b:,} entries")
        except (tk.TclError, ValueError):
            pass

    def _update_input_info(self):
        t = self.input.get("1.0", "end-1c")
        self.input_info.config(text=f"{len(t):,} characters · {len(set(t))} distinct symbols · "
                                    f"{len(t) * 8:,} bits as 8-bit ASCII")

    def _set_text(self, widget, s):
        widget.config(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", s)

    def load_example(self):
        self._set_text(self.input, EXAMPLES[self.example_var.get()])
        self._update_input_info()
        self.compress()

    def open_text(self):
        p = filedialog.askopenfilename(filetypes=[("Text files", "*.txt *.csv *.md *.html *.py"),
                                                  ("All files", "*.*")])
        if not p:
            return
        try:
            with open(p, "r", encoding="utf-8") as fh:
                s = fh.read()
        except UnicodeDecodeError:
            with open(p, "r", encoding="latin-1") as fh:
                s = fh.read()
        self._set_text(self.input, s)
        self._update_input_info()
        self.status.set(f"Loaded {os.path.basename(p)} ({len(s):,} characters)")
        self.compress()

    # ------------------------------------------------------------ pipeline
    def compress(self):
        text = self.input.get("1.0", "end-1c")
        if not text:
            messagebox.showinfo("LZW", "Type or load some text first.")
            return
        try:
            bits = int(self.bits_var.get())
            mode = self.mode_var.get()
            enc = lzw_encode(text, mode, bits)
            dec = lzw_decode(enc.codes, enc.alphabet, mode, bits)
        except (ValueError, tk.TclError) as e:
            messagebox.showerror("LZW", str(e))
            return
        self.text, self.enc, self.dec = text, enc, dec
        self.metrics = compute_metrics(text, enc, dec)
        self.file_bytes = to_file_bytes(enc)
        self.curve = ratio_curve(text, mode, bits, 30 if len(text) < 20000 else 12)

        self.fill_decode()
        self.fill_compare()
        self.fill_bits()
        self.sim_stop()
        # short inputs start at step 0 (ready to step); long ones show everything
        if len(enc.steps) <= 60:
            self.sim_reset()
        else:
            self.sim_all()
        m = self.metrics
        self.status.set(f"Compressed {m.n_symbols:,} symbols → {m.n_codes:,} codes × {m.code_width} bits = "
                        f"{m.compressed_bits:,} bits · ratio {m.ratio:.2f}:1 · "
                        f"{'lossless ✔' if m.lossless else 'MISMATCH ✘'}")

    # ---------------------------------------------------- step simulation
    def sim_reset(self):
        self.sim_stop()
        self.sim_pos = 0
        self.render_sim()

    def sim_next(self):
        if self.enc and self.sim_pos < len(self.enc.steps):
            self.sim_pos += 1
            self.render_sim()
        else:
            self.sim_stop()

    def sim_all(self):
        self.sim_stop()
        if self.enc:
            self.sim_pos = len(self.enc.steps)
            self.render_sim()

    def sim_play(self):
        if self.playing:
            self.sim_stop()
            return
        if self.enc and self.sim_pos >= len(self.enc.steps):
            self.sim_pos = 0
        self.playing = True
        self.play_btn.config(text="⏸ Pause")
        self._tick()

    def _tick(self):
        if not self.playing:
            return
        if self.enc and self.sim_pos < len(self.enc.steps):
            self.sim_next()
            self.after(int(self.speed.get()), self._tick)
        else:
            self.sim_stop()

    def sim_stop(self):
        self.playing = False
        if hasattr(self, "play_btn"):
            self.play_btn.config(text="⏵ Play")

    def render_sim(self):
        enc, k = self.enc, self.sim_pos
        steps = enc.steps
        # table
        tv = self.enc_tree
        tv.delete(*tv.get_children())
        shown = steps[:k][:MAX_ROWS]
        for s in shown:
            add = f"{s.added_code} = {phrase_view(s.added_phrase)}" if s.added_code else ("–" if s.k else "– (end)")
            tag = ("current",) if s.step == k else ()
            tv.insert("", "end", iid=str(s.step), values=(s.step, phrase_view(s.w),
                                                          phrase_view(s.k) if s.k else "end", s.output, add), tags=tag)
        if shown:
            tv.see(str(shown[-1].step))
        self.step_lbl.config(text=f"Step {k} / {len(steps)}"
                                  + (f"  (table shows first {MAX_ROWS})" if k > MAX_ROWS else ""))
        out = [str(s.output) for s in steps[:k]]
        txt = " ".join(out[:60]) + (" …" if len(out) > 60 else "")
        self.enc_out.config(text=f"Output so far ({len(out)} codes): {txt}")

        # input tracker (only for readable lengths)
        self.track.config(state="normal")
        self.track.delete("1.0", "end")
        consumed = sum(len(s.w) for s in steps[:k])
        if len(self.text) <= 400:
            self.track.insert("1.0", phrase_view(self.text))
            if k:
                cur = steps[k - 1]
                start = consumed - len(cur.w)
                self.track.tag_add("done", "1.0", f"1.{start}")
                self.track.tag_add("w", f"1.{start}", f"1.{consumed}")
                if cur.k:
                    self.track.tag_add("k", f"1.{consumed}", f"1.{consumed + 1}")
        else:
            self.track.insert("1.0", f"(input too long to animate: {len(self.text):,} characters; "
                                     f"{consumed:,} read so far)")
        self.track.config(state="disabled")

        # explanation
        if k == 0:
            init = ", ".join(f"{c} = {phrase_view(p)}" for c, p in list(enc.initial_dict.items())[:12])
            more = " …" if len(enc.initial_dict) > 12 else ""
            msg = (f"Start: dictionary = {{{init}{more}}}  ({len(enc.initial_dict)} entries), "
                   f"next free code = {max(enc.initial_dict) + 1}.\n"
                   "Press “Next step ▶” to read the longest match w, output code(w), then add w + next symbol.")
        else:
            s = steps[k - 1]
            if s.k:
                learn = (f"Add w + k = '{phrase_view(s.added_phrase)}' as code {s.added_code}."
                         if s.added_code else "Dictionary is full, so nothing new is added.")
                msg = (f"Step {s.step}: the longest match in the dictionary is w = '{phrase_view(s.w)}' "
                       f"('{phrase_view(s.w + s.k)}' is not in it).\n"
                       f"Output code({phrase_view(s.w)}) = {s.output}.  {learn}  "
                       f"Continue reading from '{phrase_view(s.k)}'.")
            else:
                msg = (f"Step {s.step}: w = '{phrase_view(s.w)}' reaches the end of the input. "
                       f"Output {s.output}. Done: {len(steps)} codes carry {len(self.text)} symbols.")
        self._set_text(self.explain, msg)
        self.explain.config(state="disabled")
        self.refresh_dict()

    def refresh_dict(self):
        if not self.enc:
            return
        enc, k = self.enc, self.sim_pos
        tv = self.dict_tree
        tv.delete(*tv.get_children())
        rows = 0
        if not self.hide_init.get():
            for c, p in enc.initial_dict.items():
                tv.insert("", "end", values=(c, phrase_view(p), len(p), "initial", "–"))
                rows += 1
        learned = [s for s in enc.steps[:k] if s.added_code]
        for s in learned[:MAX_ROWS]:
            tag = ("current", ) if s.step == k else ("learned",)
            tv.insert("", "end", iid=f"L{s.added_code}",
                      values=(s.added_code, phrase_view(s.added_phrase), len(s.added_phrase), "learned", s.step),
                      tags=tag)
        if learned:
            tv.see(f"L{learned[min(len(learned), MAX_ROWS) - 1].added_code}")
        self.dict_lbl.config(text=f"{len(enc.initial_dict)} initial + {len(learned)} learned = "
                                  f"{len(enc.initial_dict) + len(learned)} entries")

    # -------------------------------------------------------- other tabs
    def fill_decode(self):
        tv = self.dec_tree
        tv.delete(*tv.get_children())
        for s in self.dec.steps[:MAX_ROWS]:
            add = f"{s.added_code} = {phrase_view(s.added_phrase)}" if s.added_code else "–"
            tag = ("special",) if s.note.startswith("not in") else ()
            tv.insert("", "end", values=(s.step, s.code, phrase_view(s.output), add, s.note), tags=tag)
        self._set_text(self.dec_text, self.dec.text)

    def fill_compare(self):
        m = self.metrics
        ok = m.lossless
        self.banner.config(text=("✔  LOSSLESS — the decoded text is identical to the original"
                                 if ok else "✘  The decoded text differs from the original"),
                           bg=GOOD if ok else BAD)
        self._set_text(self.cmp_orig, self.text)
        self._set_text(self.cmp_dec, self.dec.text)
        self.ratio_lbl.config(text=f"Ratio {m.ratio:.2f} : 1")
        v = self.metric_vars
        v["Input symbols"].set(f"{m.n_symbols:,}")
        v["Original size"].set(f"{m.n_symbols:,} × 8 = {m.original_bits:,} bits")
        v["Compressed size"].set(f"{m.n_codes:,} × {m.code_width} = {m.compressed_bits:,} bits")
        v["Space saving"].set(f"{m.space_saving:.1f} %")
        v["Bits / symbol"].set(f"{m.bits_per_symbol:.3f}")
        v["Entropy H"].set(f"{m.entropy:.3f} bits/symbol")
        v["Code width"].set(f"{m.code_width} bits")
        v["Dictionary"].set(f"{m.dict_initial} + {m.dict_learned} = {m.dict_final}")
        lp = phrase_view(m.longest_phrase)
        v["Longest phrase"].set(f"'{lp[:24]}{'…' if len(lp) > 24 else ''}' ({len(m.longest_phrase)})")
        v[".lzw file size"].set(f"{len(self.file_bytes):,} bytes (incl. header)")
        v["Encode time"].set(f"{m.encode_ms:.3f} ms")
        v["Decode time"].set(f"{m.decode_ms:.3f} ms")
        self.draw_bars()
        self.draw_curve()

    def draw_bars(self):
        c = self.bar_canvas
        c.delete("all")
        if not self.metrics:
            return
        m = self.metrics
        W, H = c.winfo_width(), c.winfo_height()
        c.create_text(10, 12, anchor="w", text="Size comparison (bits)", font=("TkDefaultFont", 10, "bold"))
        bars = [("Original (8-bit ASCII)", m.original_bits, "#94a3b8"),
                ("Fixed-length code", m.fixed_bits, "#cbd5e1"),
                ("LZW compressed", m.compressed_bits, ACCENT),
                ("Entropy bound n·H", m.entropy_bits, "#86efac")]
        top = max(b[1] for b in bars) or 1
        x0, x1 = 150, W - 70
        bh = (H - 40) / len(bars)
        for i, (name, val, col) in enumerate(bars):
            y = 30 + i * bh
            c.create_text(x0 - 8, y + bh / 2, anchor="e", text=name, font=("TkDefaultFont", 9))
            w = max(2, (x1 - x0) * val / top)
            c.create_rectangle(x0, y + 5, x0 + w, y + bh - 5, fill=col, outline="")
            c.create_text(x0 + w + 6, y + bh / 2, anchor="w", text=f"{val:,.0f}", font=("TkDefaultFont", 9))

    def draw_curve(self):
        c = self.curve_canvas
        c.delete("all")
        pts = self.curve
        W, H = c.winfo_width(), c.winfo_height()
        c.create_text(10, 12, anchor="w", text="Compression ratio as more text is read",
                      font=("TkDefaultFont", 10, "bold"))
        if len(pts) < 2:
            c.create_text(W / 2, H / 2, text="(needs a longer input)", fill="#888")
            return
        L, R, T, B = 45, W - 15, 30, H - 28
        xmax = pts[-1][0]
        ymax = max(1.0, max(p[1] for p in pts)) * 1.1
        c.create_line(L, B, R, B, fill="#999")
        c.create_line(L, T, L, B, fill="#999")
        for frac in (0, 0.5, 1):
            yv = ymax * frac
            y = B - (B - T) * frac
            c.create_text(L - 5, y, anchor="e", text=f"{yv:.1f}", font=("TkDefaultFont", 8))
        y1 = B - (B - T) * (1 / ymax)
        c.create_line(L, y1, R, y1, fill="#f59e0b", dash=(4, 3))
        c.create_text(R, y1 - 8, anchor="e", text="1:1 (no gain)", fill="#b45309", font=("TkDefaultFont", 8))
        xy = []
        for n, r in pts:
            xy += [L + (R - L) * n / xmax, B - (B - T) * r / ymax]
        c.create_line(*xy, fill=ACCENT, width=2, smooth=True)
        c.create_text((L + R) / 2, H - 10, text=f"symbols read (0 – {xmax:,})", font=("TkDefaultFont", 8))

    def fill_bits(self):
        enc, m = self.enc, self.metrics
        self.bits_info.config(text=f"{m.n_codes:,} codes × {m.code_width} bits = {m.compressed_bits:,} bits "
                                   f"→ {len(self.file_bytes):,} bytes in the .lzw file")
        lim = 3000
        self._set_text(self.codes_txt, " ".join(map(str, enc.codes[:lim])) + (" …" if len(enc.codes) > lim else ""))
        bits = codes_to_bitstring(enc.codes[:lim], enc.code_width)
        groups = " ".join(bits[i:i + enc.code_width] for i in range(0, len(bits), enc.code_width))
        self._set_text(self.bin_txt, groups + (" …" if len(enc.codes) > lim else ""))
        header = 15 + (len(enc.alphabet.encode("utf-8")) if enc.mode == LAB else 0)
        payload = self.file_bytes[header:]
        self._set_text(self.hex_txt, " ".join(f"{b:02X}" for b in payload[:4000])
                       + (" …" if len(payload) > 4000 else ""))

    # ------------------------------------------------------- load / save
    def _need(self):
        if not self.enc:
            messagebox.showinfo("LZW", "Compress something first.")
            return False
        return True

    def save_lzw(self):
        if not self._need():
            return
        p = filedialog.asksaveasfilename(defaultextension=".lzw", filetypes=[("LZW file", "*.lzw")])
        if p:
            with open(p, "wb") as fh:
                fh.write(self.file_bytes)
            self.status.set(f"Saved {os.path.basename(p)} ({len(self.file_bytes):,} bytes)")

    def save_decoded(self):
        if not self._need():
            return
        p = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("Text", "*.txt")])
        if p:
            with open(p, "w", encoding="utf-8", newline="") as fh:
                fh.write(self.dec.text)
            self.status.set(f"Saved decoded text to {os.path.basename(p)}")

    def export_csv(self):
        if not self._need():
            return
        p = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not p:
            return
        with open(p, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["ENCODING"])
            w.writerow(["Step", "w (match)", "k (next)", "Output", "Added code", "Added phrase"])
            for s in self.enc.steps:
                w.writerow([s.step, s.w, s.k or "end", s.output, s.added_code or "", s.added_phrase or ""])
            w.writerow([])
            w.writerow(["DECODING"])
            w.writerow(["Step", "Code", "Output", "Added code", "Added phrase", "Note"])
            for s in self.dec.steps:
                w.writerow([s.step, s.code, s.output, s.added_code or "", s.added_phrase or "", s.note])
            w.writerow([])
            w.writerow(["FINAL DICTIONARY"])
            w.writerow(["Code", "Phrase"])
            for c, ph in sorted(self.enc.final_dict.items()):
                w.writerow([c, ph])
        self.status.set(f"Exported steps to {os.path.basename(p)}")

    def save_report(self):
        if not self._need():
            return
        p = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("Text", "*.txt")])
        if p:
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(metrics_report(self.text, self.enc, self.metrics))
            self.status.set(f"Saved report to {os.path.basename(p)}")

    def open_lzw(self):
        p = filedialog.askopenfilename(filetypes=[("LZW file", "*.lzw"), ("All files", "*.*")])
        if not p:
            return
        try:
            with open(p, "rb") as fh:
                data = fh.read()
            codes, alphabet, mode, bits, _ = from_file_bytes(data)
            text = lzw_decode(codes, alphabet, mode, bits).text
        except Exception as e:  # noqa: BLE001 - show any file problem to the user
            messagebox.showerror("LZW", f"Could not read this file:\n{e}")
            return
        self.mode_var.set(mode)
        self.bits_var.set(bits)
        self._set_text(self.input, text)
        self._update_input_info()
        self.compress()
        self.nb.select(2)
        self.status.set(f"Decompressed {os.path.basename(p)}: {len(data):,} bytes → {len(text):,} characters")


if __name__ == "__main__":
    LZWApp().mainloop()
