#!/usr/bin/env python3
"""
zero-token-whisper-cli — Instant Local Video & Audio Subtitle Generator.
Transcribes media locally via Faster-Whisper, formats timestamps,
and generates karaoke-style ASS, standard SRT, modern WebVTT, or clean plain TXT transcript files (0 token LLM cost).
"""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from typing import Any, List, Optional, Tuple

__version__ = "0.6.0"

WHISPER_MODELS = [
    "tiny", "tiny.en", "base", "base.en", "small", "small.en",
    "medium", "medium.en", "large-v1", "large-v2", "large-v3",
    "large-v3-turbo", "distil-large-v3",
]


def check_dependencies() -> None:
    """Verify required system tools are present."""
    if not shutil.which("ffmpeg"):
        print("[-] ffmpeg is not found on PATH. Please install ffmpeg to extract media audio.", file=sys.stderr)
        sys.exit(1)


def extract_audio(input_file: str, output_wav: str) -> None:
    cmd = [
        "ffmpeg", "-y", "-i", input_file,
        "-vn", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le",
        output_wav
    ]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True)
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or b"").decode("utf-8", "ignore").strip().splitlines()
        hint = detail[-1] if detail else "unknown ffmpeg error"
        print(f"[-] ffmpeg failed to extract audio from {input_file}: {hint}", file=sys.stderr)
        sys.exit(1)


def ass_escape(text: str) -> str:
    # Escape ASS control characters so raw transcript text cannot break Dialogue lines.
    clean = " ".join(text.split())
    return clean.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def _split_ts(seconds: float) -> Tuple[int, int, int, int]:
    """Break seconds into (h, m, s, ms), rounding to the millisecond first so a
    value like 59.9996 becomes 00:01:00,000 instead of the invalid 00:00:60,000."""
    total_ms = max(0, int(round(seconds * 1000)))
    total_s, ms = divmod(total_ms, 1000)
    h, rem = divmod(total_s, 3600)
    m, s = divmod(rem, 60)
    return h, m, s, ms


def _ass_ts(seconds: float) -> str:
    h, m, s, ms = _split_ts(seconds)
    return f"{h:d}:{m:02d}:{s:02d}.{ms // 10:02d}"


def _srt_ts(seconds: float, sep: str = ",") -> str:
    h, m, s, ms = _split_ts(seconds)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


MIN_CUE_SECONDS = 0.04

DEFAULT_MAX_CHARS = 42  # Netflix-style readability ceiling per subtitle line


# Collapse whitespace (embedded newlines break SRT/VTT cues) then greedily wrap
# into lines of at most max_chars. max_chars=0 disables wrapping. A single
# over-long word is kept intact rather than sliced.
def wrap_cue(text: str, max_chars: int = DEFAULT_MAX_CHARS) -> List[str]:
    words = text.split()
    if not words:
        return [""]
    if not max_chars:
        return [" ".join(words)]
    lines: List[str] = []
    current = words[0]
    for word in words[1:]:
        if len(current) + 1 + len(word) > max_chars:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}"
    lines.append(current)
    return lines


# Escape cue text so HTML-ish characters are not parsed as WebVTT tags.
def vtt_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;")


def sanitise_segments(segments: List[Any]) -> List[Any]:
    """Return cues with valid, strictly positive intervals.

    Whisper emits end == start (sometimes end < start) on noise-only spans.
    Those become cues players silently drop and WebVTT validators reject, so
    each cue is widened to at least MIN_CUE_SECONDS and starts never move
    backwards.
    """
    clean: List[Any] = []
    floor = 0.0
    for s in segments:
        start = max(floor, float(s.start), 0.0)
        end = max(float(s.end), start + MIN_CUE_SECONDS)
        clean.append(SimpleNamespace(start=start, end=end, text=s.text))
        floor = start
    return clean


def generate_ass(segments: List[Any], output_ass: str, highlight_keywords: Optional[List[str]] = None,
                 max_chars: int = DEFAULT_MAX_CHARS) -> None:
    segments = sanitise_segments(segments)
    keywords = [k.lower().strip() for k in (highlight_keywords or []) if k.strip()]

    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Plus Jakarta Sans,48,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,0,2,40,40,280,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    with open(output_ass, "w", encoding="utf-8") as f:
        f.write(header)
        for s in segments:
            t_start = _ass_ts(s.start)
            t_end = _ass_ts(s.end)

            text = "\\N".join(ass_escape(line).upper() for line in wrap_cue(s.text, max_chars))
            for kw in keywords:
                if kw.upper() in text:
                    text = text.replace(kw.upper(), f"{{\\c&H0038BDF8&}}{kw.upper()}{{\\c&H00FFFFFF&}}")

            f.write(f"Dialogue: 0,{t_start},{t_end},Default,,0,0,0,,{text}\n")
    print(f"[✓] Generated ASS subtitle file: {output_ass}")


def generate_srt(segments: List[Any], output_srt: str, max_chars: int = DEFAULT_MAX_CHARS) -> None:
    segments = sanitise_segments(segments)
    with open(output_srt, "w", encoding="utf-8") as f:
        for idx, s in enumerate(segments, start=1):
            t_start = _srt_ts(s.start, sep=",")
            t_end = _srt_ts(s.end, sep=",")
            body = "\n".join(wrap_cue(s.text, max_chars))
            f.write(f"{idx}\n{t_start} --> {t_end}\n{body}\n\n")
    print(f"[✓] Generated SRT subtitle file: {output_srt}")


def generate_vtt(segments: List[Any], output_vtt: str, max_chars: int = DEFAULT_MAX_CHARS) -> None:
    """Export segments to HTML5-compliant WebVTT subtitle format."""
    segments = sanitise_segments(segments)
    with open(output_vtt, "w", encoding="utf-8") as f:
        f.write("WEBVTT\n\n")
        for idx, s in enumerate(segments, start=1):
            t_start = _srt_ts(s.start, sep=".")
            t_end = _srt_ts(s.end, sep=".")
            body = "\n".join(wrap_cue(vtt_escape(s.text.replace("-->", "->")), max_chars))
            f.write(f"{idx}\n{t_start} --> {t_end}\n{body}\n\n")
    print(f"[✓] Generated WebVTT subtitle file: {output_vtt}")


def generate_txt(segments: List[Any], output_txt: str) -> None:
    """Export plain text transcript without timestamps or formatting headers."""
    segments = sanitise_segments(segments)
    with open(output_txt, "w", encoding="utf-8") as f:
        for s in segments:
            line = s.text.strip()
            if line:
                f.write(f"{line}\n")
    print(f"[✓] Generated plain text transcript file: {output_txt}")


def _max_chars_arg(value: str) -> int:
    try:
        count = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be an integer")
    if count != 0 and count < 10:
        raise argparse.ArgumentTypeError("must be 0 (no wrapping) or at least 10")
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Zero-Token Offline Subtitle Generator via Faster-Whisper.")
    parser.add_argument("media", help="Path to input video or audio file")
    parser.add_argument("--output", "-o", help="Path to output subtitle file (.ass, .srt, .vtt, or .txt)")
    parser.add_argument("--format", "-f", choices=["ass", "srt", "vtt", "txt"], help="Subtitle format (default: auto from extension, or ass)")
    parser.add_argument("--model", default="base", choices=WHISPER_MODELS,
                        help="Whisper model size (default: base)")
    parser.add_argument("--language", "-l", help="Language code (e.g. 'en', 'id'). Omit for auto-detection.")
    parser.add_argument("--device", default="cpu", choices=["cpu", "cuda"], help="Inference device (cpu, cuda, default: cpu)")
    parser.add_argument("--keywords", help="Comma-separated keywords to highlight with gold color in ASS subtitles")
    parser.add_argument("--max-chars", type=_max_chars_arg, default=DEFAULT_MAX_CHARS,
                        help=f"Wrap cue text at N characters per line; 0 disables wrapping (default: {DEFAULT_MAX_CHARS})")
    parser.add_argument("--version", action="version", version=f"zero-token-whisper-cli {__version__}")

    args = parser.parse_args()
    check_dependencies()

    media_path = Path(args.media).resolve()
    if not media_path.exists():
        print(f"[-] Input file not found: {media_path}", file=sys.stderr)
        sys.exit(1)

    # Determine output format and path
    target_format = args.format
    if not target_format:
        if args.output:
            low = args.output.lower()
            if low.endswith(".srt"):
                target_format = "srt"
            elif low.endswith(".vtt"):
                target_format = "vtt"
            elif low.endswith(".txt"):
                target_format = "txt"
            else:
                target_format = "ass"
        else:
            target_format = "ass"

    out_file = args.output or f"{media_path.stem}.{target_format}"
    Path(out_file).parent.mkdir(parents=True, exist_ok=True)

    # Safe temp wav allocation
    temp_wav_file = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    temp_wav = temp_wav_file.name
    temp_wav_file.close()

    try:
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            print("[-] faster-whisper is not installed. Install with: pip install faster-whisper", file=sys.stderr)
            sys.exit(1)

        print(f"[*] Extracting audio from: {media_path.name}")
        extract_audio(str(media_path), temp_wav)

        compute_type = "float16" if args.device == "cuda" else "int8"
        print(f"[*] Loading model '{args.model}' on {args.device} ({compute_type})...")
        model = WhisperModel(args.model, device=args.device, compute_type=compute_type)

        transcribe_kwargs = {"beam_size": 1}
        if args.language:
            transcribe_kwargs["language"] = args.language

        print(f"[*] Transcribing audio...")
        segments, info = model.transcribe(temp_wav, **transcribe_kwargs)
        segments_list = list(segments)
        print(f"[✓] Transcription finished: detected language '{info.language}' (prob: {info.language_probability:.2f})")

        if target_format == "srt":
            generate_srt(segments_list, out_file, args.max_chars)
        elif target_format == "vtt":
            generate_vtt(segments_list, out_file, args.max_chars)
        elif target_format == "txt":
            generate_txt(segments_list, out_file)
        else:
            kw_list = args.keywords.split(",") if args.keywords else []
            generate_ass(segments_list, out_file, kw_list, args.max_chars)

    finally:
        if Path(temp_wav).exists():
            Path(temp_wav).unlink()


if __name__ == "__main__":
    main()
