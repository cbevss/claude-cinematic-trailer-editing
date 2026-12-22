#!/usr/bin/env python3
"""Generate synthetic clips and a trailer music cue for testing and examples.

Every video frame carries a 16-bit machine-readable code (clip number and frame
number) as black and white blocks along the bottom, so an assembly can be checked
frame by frame against its cut list. The music is synthesised from a section plan,
so its beat times are known exactly and are written beside it as a beat timeline.

    python make_test_media.py --out out/media --spec media-spec.json

Needs NumPy, and FFmpeg on PATH (or --ffmpeg / FFMPEG).
"""
from __future__ import annotations

import argparse
import colorsys
import json
import math
import os
import subprocess
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import timecode as tc  # noqa: E402

SAMPLE_RATE = 48000
CODE_BITS = 16            # 6 bits of clip number, 10 bits of frame number
CODE_HEIGHT_FRACTION = 12  # code strip is 1/12 of the frame height

DEFAULT_SPEC = {
    "fps": "24",
    "size": [640, 360],
    "clips": [{"name": f"shot{i:02d}", "frames": 120} for i in range(1, 9)],
    "music": {
        "name": "cue", "bpm": 120, "beats_per_bar": 4,
        "sections": [
            {"label": "intro", "bars": 2, "layers": ["drone"]},
            {"label": "build", "bars": 3, "layers": ["drone", "pulse", "riser"]},
            {"label": "stopdown", "bars": 1, "layers": []},
            {"label": "climax", "bars": 3, "layers": ["drone", "pulse", "drums", "hit"]},
            {"label": "tail", "bars": 2, "layers": ["boom"]},
        ],
    },
    "effects": ["hit", "riser"],
}


def need_numpy():
    try:
        import numpy
    except ImportError:
        raise SystemExit("error: NumPy is required: python -m pip install numpy") from None
    return numpy


def code_value(clip_number: int, frame: int) -> int:
    return ((clip_number & 0x3F) << 10) | (frame & 0x3FF)


def decode_value(value: int) -> tuple[int, int]:
    return value >> 10, value & 0x3FF


def read_code(image) -> tuple[int, int] | None:
    """(clip number, frame) from an RGB array, or None if the strip is not clean black and white."""
    height, width = image.shape[:2]
    row = height - max(1, height // CODE_HEIGHT_FRACTION // 2)
    value = 0
    for bit in range(CODE_BITS):
        x = int((bit + 0.5) * width / CODE_BITS)
        level = float(image[row - 2:row + 2, x - 2:x + 3].mean())
        if 64 < level < 192:
            return None
        value = (value << 1) | (level >= 192)
    return decode_value(value)


def paint_frame(np, size, clip_number: int, frame: int, frames: int):
    """A distinct abstract 'shot' per clip: its own hue, shape and camera move."""
    width, height = size
    hue = (clip_number * 0.137) % 1.0
    top = np.array(colorsys.hsv_to_rgb(hue, 0.55, 0.42)) * 255
    bottom = np.array(colorsys.hsv_to_rgb((hue + 0.08) % 1.0, 0.7, 0.07)) * 255
    ramp = np.linspace(0, 1, height)[:, None, None]
    image = (top * (1 - ramp) + bottom * ramp) * np.ones((1, width, 1))
    progress = frame / max(1, frames - 1)
    y, x = np.mgrid[0:height, 0:width]
    scale = (0.16 + 0.10 * progress) * height * (1.0 + 0.35 * (clip_number % 3))
    direction = 1 if clip_number % 2 else -1
    cx = width * (0.5 + direction * (progress - 0.5) * 0.45)
    cy = height * (0.45 + 0.08 * math.sin(clip_number))
    kind = clip_number % 4
    if kind == 0:
        mask = (x - cx) ** 2 + (y - cy) ** 2 < scale ** 2
    elif kind == 1:
        mask = (np.abs(x - cx) < scale * 0.7) & (np.abs(y - cy) < scale)
    elif kind == 2:
        mask = np.abs(x - cx) + np.abs(y - cy) < scale * 1.3
    else:
        radius = np.hypot(x - cx, y - cy)
        mask = (radius < scale) & (radius > scale * 0.62)
    light = np.array(colorsys.hsv_to_rgb((hue + 0.5) % 1.0, 0.35, 0.95)) * 255
    image[mask] = light
    image[(mask) & (y > cy)] = light * 0.6
    strip = height - height // CODE_HEIGHT_FRACTION
    value = code_value(clip_number, frame)
    for bit in range(CODE_BITS):
        left, right = bit * width // CODE_BITS, (bit + 1) * width // CODE_BITS
        image[strip:, left:right] = 255 if value >> (CODE_BITS - 1 - bit) & 1 else 0
    return image.astype(np.uint8)


def write_clip(ffmpeg: str, path: Path, clip_number: int, frames: int, fps, size, codec: str = "h264") -> None:
    np = need_numpy()
    rate = tc.parse_fps(fps)
    encoder = {
        # long-GOP H.264, as camera and screen-capture files usually are
        "h264": ["-c:v", "libx264", "-crf", "16", "-preset", "veryfast", "-g", "48", "-pix_fmt", "yuv420p"],
        "intra": ["-c:v", "libx264", "-crf", "16", "-preset", "veryfast", "-g", "1", "-pix_fmt", "yuv420p"],
    }[codec]
    command = [ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{size[0]}x{size[1]}", "-r", f"{rate.numerator}/{rate.denominator}", "-i", "-",
               "-vf", "scale=out_color_matrix=bt709:out_range=tv", *encoder,
               "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
               "-video_track_timescale", str(rate.numerator if rate.denominator > 1 else rate.numerator * 1000),
               str(path)]
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    for frame in range(frames):
        process.stdin.write(paint_frame(np, size, clip_number, frame, frames).tobytes())
    process.stdin.close()
    if process.wait():
        raise SystemExit(f"error: FFmpeg failed writing {path.name}")


def envelope(np, count: int, attack: float, decay: float):
    t = np.arange(count) / SAMPLE_RATE
    return np.minimum(1.0, t / max(attack, 1e-4)) * np.exp(-t / decay)


def drum(np, rng, seconds: float, pitch: float, noise: float, decay: float):
    count = int(seconds * SAMPLE_RATE)
    t = np.arange(count) / SAMPLE_RATE
    sweep = pitch * (1 + 1.5 * np.exp(-t / 0.03))
    tone = np.sin(2 * np.pi * np.cumsum(sweep) / SAMPLE_RATE)
    return (tone + noise * rng.standard_normal(count)) * envelope(np, count, 0.001, decay)


def rise(np, rng, seconds: float):
    """Noise and a rising tone that peak exactly at the end."""
    count = int(seconds * SAMPLE_RATE)
    x = np.linspace(0, 1, count)
    freq = 180 * (8 ** x)
    tone = np.sin(2 * np.pi * np.cumsum(freq) / SAMPLE_RATE)
    noise = rng.standard_normal(count)
    noise = noise - np.concatenate(([0.0], noise[:-1]))  # crude high-pass
    fade = np.minimum(1.0, (1 - x) * seconds / 0.01)
    return (0.6 * tone + 0.25 * noise) * x ** 2.5 * fade


def add(np, mix, start: int, sound, gain: float) -> None:
    stop = min(len(mix), start + len(sound))
    if stop > start:
        mix[start:stop] += sound[:stop - start] * gain


def synth_music(plan: dict, seed: int = 7):
    """Return (samples, beat timeline). Silence in a section with no layers is digital zero."""
    np = need_numpy()
    rng = np.random.default_rng(seed)
    bpm, per_bar = plan["bpm"], plan.get("beats_per_bar", 4)
    beat = 60.0 / bpm
    total_beats = sum(round(s["bars"] * per_bar) for s in plan["sections"])
    mix = np.zeros(round(total_beats * beat * SAMPLE_RATE))
    beats, sections, position = [], [], 0
    for number, section in enumerate(plan["sections"]):
        start_beat, length = position, round(section["bars"] * per_bar)
        position += length
        start = round(start_beat * beat * SAMPLE_RATE)
        stop = round(position * beat * SAMPLE_RATE)
        span = (stop - start) / SAMPLE_RATE
        layers = section["layers"]
        block = np.zeros(stop - start)
        t = np.arange(stop - start) / SAMPLE_RATE
        if "drone" in layers:
            block += 0.10 * (np.sin(2 * np.pi * 55 * t) + 0.5 * np.sin(2 * np.pi * 82.5 * t)) * np.minimum(1, t / 0.5)
        for i in range(length):
            at = round(i * beat * SAMPLE_RATE)
            if "pulse" in layers:
                for half in (0, 1):
                    add(np, block, at + round(half * beat / 2 * SAMPLE_RATE),
                        drum(np, rng, beat / 2, 110, 0.05, 0.07), 0.20 + 0.10 * i / length)
            if "drums" in layers:
                add(np, block, at, drum(np, rng, beat, 70, 0.25, 0.16), 0.45 if i % per_bar == 0 else 0.30)
        if "riser" in layers:
            add(np, block, 0, rise(np, rng, span), 0.28)
        if "hit" in layers:
            add(np, block, 0, drum(np, rng, min(span, 2.0), 48, 0.5, 0.45), 0.75)
        if "boom" in layers:
            add(np, block, 0, drum(np, rng, span, 40, 0.15, 0.9), 0.80)
        if layers:
            ramp = min(len(block), int(0.004 * SAMPLE_RATE))
            block[-ramp:] *= np.linspace(1, 0, ramp)
        mix[start:stop] = block
        sections.append({"index": number, "label": section["label"], "time": round(start_beat * beat, 6),
                         "end": round(position * beat, 6), "start_bar": start_beat // per_bar + 1,
                         "sample": start})
    for i in range(total_beats):
        beats.append({"time": round(i * beat, 6), "sample": round(i * beat * SAMPLE_RATE),
                      "bar": i // per_bar + 1, "beat": i % per_bar + 1, "downbeat": i % per_bar == 0})
    peak = float(np.max(np.abs(mix))) or 1.0
    mix *= 0.89 / peak
    for section in sections:
        piece = mix[section["sample"]:round(section["end"] * SAMPLE_RATE)]
        rms = float(np.sqrt(np.mean(piece ** 2)))
        section["rms_dbfs"] = round(20 * math.log10(max(rms, 1e-6)), 2)
    loudest = max(s["rms_dbfs"] for s in sections)
    for section in sections:
        section["level_vs_loudest_db"] = round(section["rms_dbfs"] - loudest, 2)
    timeline = {
        "schema": "beat-timeline/1",
        "note": "Ground truth from the synthesiser, not an analysis.",
        "source": {"duration": round(len(mix) / SAMPLE_RATE, 6), "sample_rate": SAMPLE_RATE, "samples": len(mix)},
        "tempo": {"bpm": bpm},
        "meter": {"beats_per_bar": per_bar},
        "beats": beats,
        "downbeats": [{k: b[k] for k in ("time", "sample", "bar")} for b in beats if b["downbeat"]],
        "sections": sections,
    }
    return mix, timeline


def write_wav(path: Path, samples) -> None:
    np = need_numpy()
    data = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(np.repeat(data[:, None], 2, axis=1).tobytes())


def generate(spec: dict, out: Path, ffmpeg: str) -> list[Path]:
    np = need_numpy()
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for number, clip in enumerate(spec.get("clips", []), 1):
        path = out / f"{clip['name']}.mp4"
        write_clip(ffmpeg, path, clip.get("number", number), clip["frames"], spec["fps"], spec["size"],
                   clip.get("codec", "h264"))
        written.append(path)
    if "music" in spec:
        samples, timeline = synth_music(spec["music"])
        path = out / f"{spec['music']['name']}.wav"
        write_wav(path, samples)
        (out / f"{spec['music']['name']}.timeline.json").write_text(
            json.dumps(timeline, indent=1) + "\n", encoding="utf-8")
        written.append(path)
    rng = np.random.default_rng(11)
    effects = {"hit": lambda: drum(np, rng, 1.0, 45, 0.6, 0.22) * 0.55,
               "riser": lambda: rise(np, rng, 2.0) * 0.55}
    for name in spec.get("effects", []):
        path = out / f"{name}.wav"
        sound = effects[name]()
        write_wav(path, sound / max(1.0, float(np.max(np.abs(sound))) / 0.89))
        written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate coded test clips and a synthetic trailer cue.")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--spec", type=Path, help="JSON spec; default is eight 24 fps clips and a 22 s cue")
    parser.add_argument("--ffmpeg", default=os.environ.get("FFMPEG", "ffmpeg"))
    args = parser.parse_args(argv)
    spec = json.loads(args.spec.read_text(encoding="utf-8")) if args.spec else DEFAULT_SPEC
    try:
        written = generate(spec, args.out, args.ffmpeg)
    except FileNotFoundError:
        print(f"error: {args.ffmpeg} not found; put FFmpeg on PATH or set FFMPEG", file=sys.stderr)
        return 2
    print(f"wrote {len(written)} media files to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
