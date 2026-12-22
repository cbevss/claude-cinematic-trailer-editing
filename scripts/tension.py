#!/usr/bin/env python3
"""Plan a tension curve and measure a cut against it.

Planned: the intensity values of a beat sheet's sections. Measured: cutting rate
(cuts per second in a sliding window) and, with --audio, the short-window level of
the mix. The measure is a proxy: it cannot see performance, camera movement or
meaning. Use it to find flat stretches, a climax that comes early and a stop-down
that does not drop.

    python tension.py cutlist.json --sheet sheet.json --audio mix.wav --plot tension.png
    python tension.py cutlist.json --json
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cutlist  # noqa: E402
import timecode as tc  # noqa: E402

STEP = 0.25          # seconds between samples
WINDOW = 2.0         # seconds of picture around each sample
CUT_WEIGHT = 0.6     # share of the measure given to cutting rate when audio is present
FLOOR_DB = -48.0     # level treated as silence


def sample_times(duration: float) -> list[float]:
    return [i * STEP + STEP / 2 for i in range(int(math.ceil(duration / STEP - 1e-9)))]


def cutting_rate(cuts: list[float], times: list[float], duration: float, window: float = WINDOW) -> list[float]:
    """Cuts per second in a window centred on each time, shortened at the two ends."""
    rates = []
    for t in times:
        low, high = max(0.0, t - window / 2), min(duration, t + window / 2)
        rates.append(sum(1 for c in cuts if low <= c < high) / max(STEP, high - low))
    return rates


def planned_curve(sheet: dict, times: list[float]) -> list[float]:
    values = []
    for t in times:
        value = 0.0
        for section in sheet["sections"]:
            start, end = section["start_seconds"], section["end_seconds"]
            if start <= t < end:
                a, b = section["intensity"]
                value = a + (b - a) * (t - start) / (end - start)
                break
        values.append(value)
    return values


def wav_levels(path: Path, times: list[float]) -> list[float]:
    """RMS level in dBFS of each STEP-long slice of a PCM WAV (16, 24 or 32 bit)."""
    raw = Path(path).read_bytes()
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError(f"{path} is not a WAV file")
    position, channels, rate, bits, data = 12, 0, 0, 0, b""
    while position + 8 <= len(raw):
        tag, size = raw[position:position + 4], struct.unpack("<I", raw[position + 4:position + 8])[0]
        body = raw[position + 8:position + 8 + size]
        if tag == b"fmt ":
            _, channels, rate = struct.unpack("<HHI", body[:8])
            bits = struct.unpack("<H", body[14:16])[0]
        elif tag == b"data":
            data = body
        position += 8 + size + (size & 1)
    if bits not in (16, 24, 32) or not channels or not data:
        raise ValueError("need 16, 24 or 32-bit integer PCM WAV")
    width = bits // 8
    frame = width * channels
    full = float(1 << (bits - 1))
    levels = []
    for t in times:
        start = int((t - STEP / 2) * rate)
        chunk = data[start * frame:(start + int(STEP * rate)) * frame]
        # every 4th frame is plenty for a level estimate and keeps pure Python quick
        total, count = 0.0, 0
        for offset in range(0, len(chunk) - width + 1, frame * 4):
            value = int.from_bytes(chunk[offset:offset + width], "little", signed=True) / full
            total += value * value
            count += 1
        rms = math.sqrt(total / count) if count else 0.0
        levels.append(20 * math.log10(rms) if rms > 0 else -120.0)
    return levels


def measure(data: dict, sheet: dict | None = None, audio: Path | None = None) -> dict:
    fps = data["fps"]
    events = cutlist.layout(data)
    duration = tc.frame_to_seconds(cutlist.total_frames(data), fps)
    times = sample_times(duration)
    cuts = [tc.frame_to_seconds(e["record_in"], fps) for e in events[1:]]
    rates = cutting_rate(cuts, times, duration)
    top = max(rates) or 1.0
    intensity = [r / top for r in rates]
    levels = None
    if audio:
        levels = wav_levels(audio, times)
        loud = max(levels)
        scaled = [max(0.0, 1.0 - (loud - v) / (loud - FLOOR_DB)) if loud > FLOOR_DB else 0.0 for v in levels]
        intensity = [CUT_WEIGHT * c + (1 - CUT_WEIGHT) * a for c, a in zip(intensity, scaled)]
    result = {"duration_seconds": round(duration, 3), "times": [round(t, 3) for t in times],
              "cuts_per_second": [round(r, 3) for r in rates],
              "level_dbfs": [round(v, 1) for v in levels] if levels else None,
              "measured": [round(v, 3) for v in intensity], "planned": None, "sections": [], "findings": []}

    shots = [(e["record_in"], tc.frame_to_seconds(e["duration"], fps))
             for e in events if e["type"] == "clip"]
    peak_at = times[max(range(len(times)), key=lambda i: intensity[i])]
    result["peak_seconds"] = round(peak_at, 3)
    if peak_at < duration * 0.5:
        result["findings"].append(f"peak at {peak_at:.1f} s of {duration:.1f}: the climax arrives in the first half")

    if sheet:
        planned = planned_curve(sheet, times)
        result["planned"] = [round(v, 3) for v in planned]
        previous = None
        for section in sheet["sections"]:
            start, end = section["start_seconds"], section["end_seconds"]
            inside = [v for t, v in zip(times, intensity) if start <= t < end]
            lengths = [d for s, d in shots if section["start_frame"] <= s < section["end_frame"]]
            entry = {"name": section["name"], "kind": section.get("kind", "picture"),
                     "planned": round(statistics.fmean(section["intensity"]), 3),
                     "measured": round(statistics.fmean(inside), 3) if inside else 0.0,
                     "shots": len(lengths),
                     "median_shot_seconds": round(statistics.median(lengths), 3) if lengths else None}
            result["sections"].append(entry)
            if entry["kind"] == "stopdown":
                if levels:
                    # judge silence by the middle of the gap; the edges share a window with sound
                    quiet = [v for t, v in zip(times, levels) if start + STEP / 2 <= t <= end - STEP / 2]
                    placed = [a.get("track", "A1") for a in data.get("audio", []) if a.get("track", "A1") != "A1"
                              and a["record_in"] < section["end_frame"]
                              and a["record_in"] + a["duration"] > section["start_frame"]]
                    if quiet and statistics.median(quiet) > -36:
                        reason = (f"sound on {', '.join(sorted(set(placed)))}; right if that is the one line or "
                                  "effect the gap is for" if placed else "is not a stop-down")
                        result["findings"].append(f"{entry['name']}: median level "
                                                  f"{statistics.median(quiet):.0f} dBFS, {reason}")
                if previous and entry["measured"] > previous["measured"] - 0.15:
                    result["findings"].append(f"{entry['name']} barely drops below {previous['name']}")
            previous = entry
        picture = [e for e in result["sections"] if e["kind"] == "picture"]
        climax = [e for e in picture if e["name"] == "climax"]
        if climax and climax[0]["measured"] < max(e["measured"] for e in picture) - 1e-9:
            loudest = max(picture, key=lambda e: e["measured"])
            result["findings"].append(f"{loudest['name']} measures higher than the climax")
    return result


def plot(result: dict, sheet: dict | None, out: Path, title: str) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        raise ValueError("--plot needs matplotlib: python -m pip install matplotlib") from None
    fig, axes = plt.subplots(2, 1, figsize=(9.6, 4.8), sharex=True, height_ratios=[2.4, 1], dpi=100)
    top, bottom = axes
    times = result["times"]
    if result["planned"]:
        top.plot(times, result["planned"], color="#8a63d2", linewidth=2, linestyle="--", label="planned")
    top.plot(times, result["measured"], color="#d1495b", linewidth=2, label="measured")
    top.set_ylim(-0.02, 1.1)
    top.set_ylabel("intensity (0-1)")
    top.set_title(title)
    if sheet:
        for i, section in enumerate(sheet["sections"]):
            top.axvline(section["start_seconds"], color="#bbbbbb", linewidth=0.8)
            top.text(section["start_seconds"] + 0.1, 1.04 - 0.07 * (i % 2), section["name"], fontsize=7)
    top.legend(loc="lower center", ncols=2, fontsize=8, frameon=False)
    bottom.fill_between(times, result["cuts_per_second"], color="#2e4057", step="mid")
    bottom.set_ylabel("cuts per s")
    bottom.set_xlabel("seconds")
    bottom.set_xlim(0, result["duration_seconds"])
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure a cut's tension curve against its beat sheet.")
    parser.add_argument("cutlist", type=Path)
    parser.add_argument("--sheet", type=Path, help="trailer-beatsheet/1 JSON with the planned curve")
    parser.add_argument("--audio", type=Path, help="mixed PCM WAV, e.g. mix.wav from render_assembly.py --work")
    parser.add_argument("--plot", type=Path, help="write a PNG (needs matplotlib)")
    parser.add_argument("--json", action="store_true", help="print the full result")
    args = parser.parse_args(argv)
    try:
        data = cutlist.load(args.cutlist)
        sheet = json.loads(args.sheet.read_text(encoding="utf-8")) if args.sheet else None
        result = measure(data, sheet, args.audio)
        if args.plot:
            plot(result, sheet, args.plot, data.get("title", args.cutlist.stem))
    except (cutlist.CutListError, ValueError, OSError, KeyError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=1))
        return 0
    for s in result["sections"]:
        median = f"{s['median_shot_seconds']:.2f} s" if s["median_shot_seconds"] else "-"
        print(f"{s['name']:<14} planned {s['planned']:.2f}  measured {s['measured']:.2f}  "
              f"shots {s['shots']:>2}  median {median}")
    print(f"peak at {result['peak_seconds']:.2f} s of {result['duration_seconds']:.2f} s")
    for finding in result["findings"]:
        print(f"finding: {finding}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
