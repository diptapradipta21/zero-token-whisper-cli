# 🎬 Zero-Token Whisper CLI

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://opensource.org/licenses/MIT)
[![Zero Token Cost](https://img.shields.io/badge/LLM%20Tokens-0-green.svg)](#)
[![Faster-Whisper](https://img.shields.io/badge/Engine-Faster--Whisper-orange.svg)](#)

> **Offline local video & audio subtitle generator. Produces karaoke-style ASS, standard SRT, and modern HTML5 WebVTT subtitles with keyword highlights without burning AI tokens.**

---

## ⚡ Quick Start

```bash
# Generate ASS subtitles with highlighted golden keywords
python3 subtitler.py video.mp4 --keywords "AI,token,viral,profit"

# Generate standard SRT subtitles
python3 subtitler.py video.mp4 -o output.srt

# Generate HTML5 WebVTT subtitles
python3 subtitler.py video.mp4 -o output.vtt

# Specify language and Whisper model size
python3 subtitler.py video.mp4 -l en --model small

# Keep every subtitle line under 32 characters (0 turns wrapping off)
python3 subtitler.py video.mp4 -o output.srt --max-chars 32
```

---

## ⚙️ Options & Flags
- `--output`, `-o`: Output file path (`.ass`, `.srt`, or `.vtt`).
- `--format`, `-f`: Explicit format selection (`ass`, `srt`, or `vtt`, auto-detected by default).
- `--language`, `-l`: Force transcription language code (e.g. `en`, `id`).
- `--model`: Model size (`tiny`, `base`, `small`, `medium`, `large-v3`, `large-v3-turbo`, `distil-large-v3`, ...). Validated up front, so a typo fails before any audio is processed.
- `--device`: Compute device (`cpu` or `cuda`).
- `--keywords`: Comma-separated words to highlight in karaoke ASS style.
- `--max-chars`: Wrap cue text at N characters per line (default 42, `0` disables wrapping). Values below 10 are rejected, and an over-long single word is kept whole instead of sliced.
- `--version`: Print the CLI version and exit.

Transcript text is sanitised before export: whitespace is collapsed so embedded newlines and blank lines cannot split an SRT/WebVTT cue, braces are escaped in ASS `Dialogue` lines, `&` and `<` are entity-escaped in WebVTT cue text, and `-->` is neutralised. Cue bodies are word-wrapped to `--max-chars` (ASS uses `\N` breaks), so long Whisper segments stay readable on phones instead of running off screen. ffmpeg failures exit with the failing reason instead of a traceback.

Timestamps are rounded to the millisecond before splitting, so a boundary like `59.9996s` renders as `00:01:00,000` (`0:01:00.00` in ASS) instead of the invalid `00:00:60,000`. Negative starts clamp to zero. Degenerate cues (Whisper sometimes returns `end == start`, or even `end < start`, on noise-only spans) are widened to at least 40 ms and never start before the previous cue, because players silently drop zero-duration cues and WebVTT validators reject them. Missing output directories are created automatically, and a missing `faster-whisper` install is reported before ffmpeg spends minutes extracting audio.

---

## 📄 License
MIT License - Copyright (c) 2026 Fajar Indra Pradipta Gajah.

## 🧪 Testing

```bash
python3 -m unittest discover tests
```
