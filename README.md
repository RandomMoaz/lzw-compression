<div align="center">

# 🗜️ LZW Dictionary Compression Simulator

### Watch the LZW algorithm build its dictionary, one step at a time 🧠📖

![Python](https://img.shields.io/badge/Python-3.8%2B-3776AB?logo=python&logoColor=white)
![GUI](https://img.shields.io/badge/GUI-Tkinter-blue)
![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)
![Tests](https://img.shields.io/badge/tests-10%20passing-success)
![Lossless](https://img.shields.io/badge/compression-lossless%20✔-green)

**Fundamentals of Multimedia · Project 10**

<img src="LZW_Project/screenshots/1_encoding_steps.png" alt="Encoding steps tab" width="850">

</div>

---

## 📑 Table of Contents

- [✨ What is this?](#-what-is-this)
- [🚀 Features](#-features)
- [📸 Screenshots](#-screenshots)
- [⚡ Quick Start](#-quick-start)
- [🎬 Quick Demo (2 minutes)](#-quick-demo-2-minutes)
- [🧮 How LZW Works](#-how-lzw-works)
- [📊 Results on the Sample Files](#-results-on-the-sample-files)
- [💾 The `.lzw` File Format](#-the-lzw-file-format)
- [📁 Project Structure](#-project-structure)
- [🧪 Running the Tests](#-running-the-tests)
- [🔧 Troubleshooting](#-troubleshooting)

---

## ✨ What is this?

**LZW (Lempel–Ziv–Welch)** is a *lossless dictionary* compression method used in GIF, TIFF and the classic Unix `compress`. Instead of coding single characters, it **learns repeated phrases while reading** and replaces each one with a short code.

This simulator turns the algorithm into something you can **see**:

- 🟨 which phrase was matched,
- 🟦 which symbol comes next,
- 📖 which new entry is added to the dictionary,
- 🔢 which code is sent, and how it looks as **real bits** in a file.

Everything is written by hand in pure Python: encoder, decoder, bit packing and file format. **No `pip install` needed.** 🎉

---

## 🚀 Features

| | Feature | Description |
|---|---|---|
| ▶️ | **Step-by-step encoding** | Next step, Play / Pause with adjustable speed, Reset and Show all |
| 🎨 | **Colour-coded input** | Grey = already read · Yellow = match `w` · Blue = next symbol `k` |
| 📖 | **Live dictionary** | Grows with the simulation; learned phrases are highlighted |
| 🔓 | **Step-by-step decoding** | Rebuilds the dictionary from codes; the tricky *special case* is shown in 🟥 red |
| 📊 | **Metrics & charts** | Ratio, space saving, bits/symbol, entropy H, timing, size bar chart and a "ratio vs. text read" curve |
| 🔢 | **Bit stream view** | Decimal codes → fixed-width binary → packed hex bytes |
| 🔀 | **Two dictionary modes** | **Lab** (only the message symbols, codes from 1) or **ASCII** (256 entries, codes 0–255) |
| 📏 | **Configurable code size** | Choose the max code size in bits (e.g. 12 bits → 4,096 entries) |
| 💾 | **Real compressed files** | Save to `.lzw`, then open and decompress it again |
| 📤 | **Export** | Decoded text, steps as **CSV**, and a full **text report** |
| ✅ | **Lossless check** | Green banner confirms decoded text == original |

---

## 📸 Screenshots

### 1️⃣ Encoding Steps
Follow the encoder as it reads the input. Every row shows the match `w`, the next symbol `k`, the code sent, and the new dictionary entry. A plain-English explanation of the current step appears above the table.

<img src="LZW_Project/screenshots/1_encoding_steps.png" alt="Encoding steps" width="850">

### 2️⃣ Dictionary
The full dictionary: the initial entries plus every phrase learned while reading (you can hide the initial entries).

<img src="LZW_Project/screenshots/2_dictionary.png" alt="Dictionary" width="850">

### 3️⃣ Decoding Steps
The decoder starts from the same initial dictionary and rebuilds it from the codes alone. 🟥 **Red rows** mark the famous special case: a code that is *not in the dictionary yet*, solved as `prev + first symbol of prev`.

<img src="LZW_Project/screenshots/3_decoding_steps.png" alt="Decoding steps" width="850">

### 4️⃣ Compare & Metrics
Before / after text, a ✔ **LOSSLESS** banner, every performance metric, a size comparison chart (original vs. fixed-length vs. LZW vs. entropy bound) and a curve showing how the ratio improves as LZW learns.

<img src="LZW_Project/screenshots/4_compare_metrics.png" alt="Compare and metrics" width="850">

### 5️⃣ Bit Stream
What actually gets stored: output codes in decimal, the same codes as fixed-width binary, and the packed bytes (hex) written to the `.lzw` file.

<img src="LZW_Project/screenshots/5_bit_stream.png" alt="Bit stream" width="850">

---

## ⚡ Quick Start

### 1. Requirements 🐍
- **Python 3** from [python.org](https://www.python.org/downloads/)
  - 🪟 Windows: tick **"Add python.exe to PATH"** during setup.
- That's it! Tkinter comes with Python. No extra packages.

### 2. Get the code 📥
```bash
git clone https://github.com/RandomMoaz/lzw-compression.git
cd lzw-compression/LZW_Project
```
Or click **Code → Download ZIP** on GitHub, extract it, and open the `LZW_Project` folder.

### 3. Run it ▶️

| OS | How |
|---|---|
| 🪟 **Windows** | Double-click `LZW_Simulator.py`, or run `python LZW_Simulator.py` |
| 🍎 **macOS** / 🐧 **Linux** | `python3 LZW_Simulator.py` |
| 💻 **VS Code / PyCharm** | Open `LZW_Project/LZW_Simulator.py` and press **Run** |

> ⚠️ If you downloaded the ZIP, extract the whole folder first. Don't run it from inside the zip.
>
> 🐧 Linux only: if you see `No module named tkinter`, run `sudo apt install python3-tk`

---

## 🎬 Quick Demo (2 minutes)

1. 📝 Pick **"Lab 08: ABABABA"** and press **Next step ▶** four times → output **`1 2 3 5`**
2. 📖 Open the **Dictionary** tab → `3 = AB`, `4 = BA`, `5 = ABA`
3. 🔓 Open **Decoding steps** → the 🟥 red row is the special case (code `5`)
4. 📊 Open **Compare & metrics** → **56 bits → 12 bits**, ratio **4.67 : 1**, ✔ LOSSLESS
5. 💾 Click **Save compressed (.lzw)**, then **Open .lzw file and decompress…** to get the text back

---

## 🧮 How LZW Works

### 🔐 Encoding
```
1. Start with a dictionary of single symbols
2. w = the longest phrase (from the current position) that is already in the dictionary
3. Output code(w)
4. Add  w + next symbol  as a new dictionary entry
5. Continue reading from that next symbol and repeat
```

### 🔓 Decoding
```
1. Start with the SAME initial dictionary
2. For each code: output its phrase
3. Add  prev + first symbol of the current phrase
4. ⚠️ Special case: if the code is not in the dictionary yet,
   the phrase is  prev + first symbol of prev
```

### 🧪 Worked example: `ABABABA`
Initial dictionary: `1 = A`, `2 = B`

| Step | w (match) | k (next) | Output | Add to dictionary |
|:---:|:---:|:---:|:---:|:---:|
| 1 | A | B | **1** | 3 = AB |
| 2 | B | A | **2** | 4 = BA |
| 3 | AB | A | **3** | 5 = ABA |
| 4 | ABA | – | **5** | – |

📦 Output: `1 2 3 5` → 4 codes × 3 bits = **12 bits** (vs. 7 × 8 = 56 bits) → **4.67 : 1** 🎉

### 📐 Metrics used
| Metric | Formula |
|---|---|
| Original size | `n × 8` bits |
| Compressed size | `number of codes × code width` |
| Compression ratio | `original bits / compressed bits` |
| Space saving | `(1 − compressed / original) × 100 %` |
| Entropy | `H = − Σ p(x) · log₂ p(x)` bits/symbol |

---

## 📊 Results on the Sample Files

All results use the **Lab** dictionary and a 12-bit max code size. Every one decodes back perfectly ✅

| Sample | Symbols | Original | Compressed | Ratio | Saving |
|---|---:|---:|---:|---:|---:|
| 🔁 `ABABABA` | 7 | 56 bits | 12 bits | **4.67 : 1** | 78.6 % |
| 🖼️ Image row `WWWWWBBBWW…` | 76 | 608 bits | 125 bits | **4.86 : 1** | 79.4 % |
| 🪄 `ABRACADABRA` | 11 | 88 bits | 36 bits | 2.44 : 1 | 59.1 % |
| 🎭 `TOBEORNOTTOBEORTOBEORNOT` | 24 | 192 bits | 80 bits | 2.40 : 1 | 58.3 % |
| 📄 Long text | 3,392 | 27,136 bits | 12,804 bits | 2.12 : 1 | 52.8 % |
| 🌧️ Sentence | 62 | 496 bits | 246 bits | 2.02 : 1 | 50.4 % |
| 🎲 Random-ish | 22 | 176 bits | 132 bits | 1.33 : 1 | 25.0 % |

💡 **Takeaway:** the more *repetition* in the data, the better LZW compresses. Random data has nothing to learn, so it barely shrinks.

---

## 💾 The `.lzw` File Format

A small custom binary format, packed by hand (big-endian):

| Field | Size | Meaning |
|---|---|---|
| 🏷️ Magic | 4 bytes | `LZW1` |
| 🔀 Mode | 1 byte | `0` = Lab, `1` = ASCII |
| 📏 Code width | 1 byte | Bits per code in the stream |
| 🔝 Max bits | 1 byte | Max code size used while encoding |
| 🔢 Code count | 4 bytes | Number of codes |
| 🔤 Alphabet length | 4 bytes | Bytes of alphabet (Lab mode only) |
| 🔤 Alphabet | variable | UTF-8 symbols of the initial dictionary |
| 📦 Payload | variable | Codes packed as fixed-width bits, last byte zero-padded |

---

## 📁 Project Structure

```
lzw-compression/
├── 📖 README.md                  ← you are here
└── 📂 LZW_Project/
    ├── 🐍 LZW_Simulator.py       ← THE PROGRAM (everything in one file, run this)
    ├── 📂 samples/               ← test inputs
    │   ├── abracadabra.txt
    │   ├── image_row.txt
    │   ├── lab_ababab.txt
    │   ├── long_text.txt
    │   ├── random.txt
    │   ├── sentence.txt
    │   ├── sentence.lzw          ← open with "Open .lzw file and decompress…"
    │   └── tobeornot.txt
    ├── 📂 screenshots/           ← pictures of every tab
    └── 📂 source_code/           ← same program split into modules, for reading
        ├── ⚙️ lzw_core.py        ← algorithm: encoder, decoder, dictionary, file format, metrics
        ├── 🖥️ lzw_gui.py         ← the Tkinter window
        └── 🧪 test_lzw.py        ← 10 unit tests
```

---

## 🧪 Running the Tests

From inside the `LZW_Project` folder:

```bash
python source_code/test_lzw.py
```

```
Ran 10 tests in 0.36s

OK ✅
```

The tests cover:
- ✔️ Lab 08 `ABABABA` output codes and compression ratio
- ✔️ The decoder's special case (code not yet in the dictionary)
- ✔️ `TOBEORNOT…` in ASCII mode
- ✔️ Random input round-trip
- ✔️ A small dictionary cap (dictionary stops growing when full)
- ✔️ Unicode text in Lab mode, and ASCII mode rejecting it
- ✔️ Bit packing / unpacking
- ✔️ Full `.lzw` file round-trip

---

## 🔧 Troubleshooting

| Problem | Fix |
|---|---|
| ❌ `python` is not recognized | Reinstall Python and tick **"Add python.exe to PATH"** |
| ❌ `No module named tkinter` (Linux) | `sudo apt install python3-tk` |
| ❌ "ASCII mode only supports characters 0–255" | Your text has Unicode (e.g. Arabic or emoji). Switch to the **Lab** dictionary mode |
| ❌ Program won't start from the zip | Extract the whole folder first |

---

<div align="center">

### 🎓 Made for *Fundamentals of Multimedia* · Project 10

**If this helped you understand LZW, give it a ⭐!**

</div>
