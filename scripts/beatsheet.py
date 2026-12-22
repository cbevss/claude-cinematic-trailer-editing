#!/usr/bin/env python3
"""Build a trailer beat sheet for a duration, snapped to the music.

Section boundaries come from a preset (templates/beatsheet-presets.json), then move
to the nearest music section change or downbeat. The music can be a beat-timeline/1
JSON (as written by audio-beat-analysis or make_test_media.py) or a plain tempo.

    python beatsheet.py --preset teaser-30 --fps 24 --timeline cue.timeline.json --out sheet.json
    python beatsheet.py --preset trailer-60 --fps 23.976 --bpm 96 --duration 60 --markdown
    python beatsheet.py --list
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import timecode as tc  # noqa: E402

PRESETS_PATH = Path(__file__).resolve().parent.parent / "templates" / "beatsheet-presets.json"
STEADY_SECONDS = 0.005   # beats further than this from a constant tempo are carried one by one
DEFAULT_DURATIONS = {"teaser-15": 15, "teaser-30": 30, "trailer-60": 60, "trailer-90": 90, "trailer-150": 150}


def load_presets(path: Path = PRESETS_PATH) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("schema") != "trailer-presets/1":
        raise ValueError(f"{path}: not a trailer-presets/1 file")
    return data["presets"]


def constant_grid(bpm: float, duration: float, beats_per_bar: int = 4, offset: float = 0.0) -> dict:
    if not 20 <= bpm <= 300:
        raise ValueError("bpm must be between 20 and 300")
    period = 60.0 / bpm
    beats, i = [], 0
    while offset + i * period <= duration + 1e-9:
        beats.append({"time": offset + i * period, "downbeat": i % beats_per_bar == 0,
                      "bar": i // beats_per_bar + 1, "beat": i % beats_per_bar + 1})
        i += 1
    return {"tempo": {"bpm": bpm}, "meter": {"beats_per_bar": beats_per_bar}, "beats": beats, "sections": []}


def raw_boundaries(sections: list[dict], duration: float) -> list[float]:
    """Unsnapped section edges in seconds: fixed lengths first, shares split the rest."""
    fixed = sum(s.get("seconds", 0.0) for s in sections)
    share = sum(s.get("share", 0.0) for s in sections)
    free = duration - fixed
    if free <= 0 or share <= 0:
        raise ValueError(f"{duration:g} s is too short for this preset ({fixed:g} s of fixed sections)")
    edges = [0.0]
    for section in sections:
        length = section.get("seconds", free * section.get("share", 0.0) / share)
        edges.append(edges[-1] + length)
    edges[-1] = duration
    return edges


def snap(time: float, music: dict, low: float, high: float) -> tuple[float, str]:
    """Move an edge to the music. Preference: section change, then downbeat, then beat."""
    bpm = music["tempo"]["bpm"]
    beat = 60.0 / bpm
    bar = beat * music.get("meter", {}).get("beats_per_bar", 4)
    choices = (
        ("section", [s["time"] for s in music.get("sections", [])], bar),
        ("downbeat", [b["time"] for b in music["beats"] if b.get("downbeat")], bar / 2),
        ("beat", [b["time"] for b in music["beats"]], beat),
    )
    for name, points, tolerance in choices:
        usable = [p for p in points if low - 1e-6 <= p <= high + 1e-6 and abs(p - time) <= tolerance + 1e-6]
        if usable:
            return min(usable, key=lambda p: abs(p - time)), name
    return min(max(time, low), high), "none"


def build(preset: list[dict], duration: float, fps, music: dict | None = None,
          preset_name: str = "custom") -> dict:
    rate = tc.parse_fps(fps)
    total = tc.seconds_to_frame(duration, rate, "nearest")
    edges = raw_boundaries(preset, duration)
    snapped, how = [0.0], ["start"]
    notes = []
    if music:
        beat = 60.0 / music["tempo"]["bpm"]
        for i in range(1, len(edges) - 1):
            remaining = len(edges) - 1 - i
            # keep at least one beat for this section and each one still to come
            time, kind = snap(edges[i], music, snapped[-1] + beat, duration - remaining * beat)
            snapped.append(time)
            how.append(kind)
            if kind == "none":
                notes.append(f"edge before {preset[i]['name']} at {edges[i]:.2f} s has no beat nearby")
        last_beat = music["beats"][-1]["time"] if music["beats"] else 0.0
        if last_beat + beat < duration - 0.05:
            notes.append(f"music grid ends near {last_beat + beat:.2f} s, before the {duration:g} s runtime")
    else:
        snapped += edges[1:-1]
        how += ["none"] * (len(edges) - 2)
    snapped.append(duration)

    sections = []
    for i, spec in enumerate(preset):
        start, end = snapped[i], snapped[i + 1]
        first = tc.seconds_to_frame(start, rate)
        last = total if i == len(preset) - 1 else tc.seconds_to_frame(end, rate)
        if last <= first:
            raise ValueError(f"section {spec['name']} has no frames; lengthen the trailer or slow the preset")
        section = {"name": spec["name"], "kind": spec.get("kind", "picture"),
                   "start_seconds": round(start, 6), "end_seconds": round(end, 6),
                   "start_frame": first, "end_frame": last,
                   "start_timecode": tc.frames_to_timecode(first, rate),
                   "intensity": spec["intensity"], "snapped_to": how[i]}
        if "seconds" in spec and abs(end - start - spec["seconds"]) > 0.35 * spec["seconds"]:
            notes.append(f"{spec['name']} became {end - start:.2f} s on the music grid "
                         f"(preset asks {spec['seconds']:g} s); move an edge by hand if that is wrong")
        if "shot" in spec:
            mean = sum(spec["shot"]) / 2
            section["shot_seconds"] = spec["shot"]
            section["shots_estimate"] = max(1, round((end - start) / mean))
        sections.append(section)
    sheet = {"schema": "trailer-beatsheet/1", "preset": preset_name, "fps": str(rate),
             "duration_seconds": duration, "duration_frames": total, "sections": sections, "notes": notes}
    if music:
        sheet["grid"] = {"bpm": music["tempo"]["bpm"],
                         "beats_per_bar": music.get("meter", {}).get("beats_per_bar", 4),
                         "offset_seconds": music["beats"][0]["time"] if music["beats"] else 0.0}
        times = [b["time"] for b in music["beats"]]
        if any(abs(t - times[0] - i * beat) > STEADY_SECONDS for i, t in enumerate(times)):
            sheet["grid"]["beats"] = times
    return sheet


def markdown(sheet: dict) -> str:
    lines = [f"# Beat sheet: {sheet['preset']}, {sheet['duration_seconds']:g} s at {sheet['fps']} fps", "",
             "| Section | In | Seconds | Frames | Shots | Shot length | Tension | Edge on |",
             "|---|---|---|---|---|---|---|---|"]
    for s in sheet["sections"]:
        length = s["end_seconds"] - s["start_seconds"]
        shot = f"{s['shot_seconds'][0]:g} to {s['shot_seconds'][1]:g} s" if "shot_seconds" in s else "-"
        lines.append(f"| {s['name']} | {s['start_timecode']} | {length:.2f} | "
                     f"{s['end_frame'] - s['start_frame']} | {s.get('shots_estimate', '-')} | {shot} | "
                     f"{s['intensity'][0]:g} to {s['intensity'][1]:g} | {s['snapped_to']} |")
    if sheet["notes"]:
        lines += [""] + [f"- {note}" for note in sheet["notes"]]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a trailer beat sheet snapped to the music.")
    parser.add_argument("--preset", default="teaser-30", help="preset name (see --list)")
    parser.add_argument("--presets-file", type=Path, default=PRESETS_PATH)
    parser.add_argument("--list", action="store_true", help="list presets and exit")
    parser.add_argument("--duration", type=float, help="runtime in seconds (default: the preset's)")
    parser.add_argument("--fps", default="24")
    parser.add_argument("--timeline", type=Path, help="beat-timeline/1 JSON of the music edit")
    parser.add_argument("--bpm", type=float, help="constant tempo, when there is no timeline")
    parser.add_argument("--beats-per-bar", type=int, default=4)
    parser.add_argument("--first-beat", type=float, default=0.0, help="seconds to bar 1 beat 1, with --bpm")
    parser.add_argument("--out", type=Path, help="write the sheet as JSON")
    parser.add_argument("--markdown", action="store_true", help="print a table instead of JSON")
    args = parser.parse_args(argv)
    try:
        presets = load_presets(args.presets_file)
        if args.list:
            for name, sections in presets.items():
                print(f"{name:<12} {', '.join(s['name'] for s in sections)}")
            return 0
        if args.preset not in presets:
            raise ValueError(f"unknown preset {args.preset!r}; choose from {', '.join(presets)}")
        duration = args.duration or DEFAULT_DURATIONS.get(args.preset)
        if not duration or duration <= 0:
            raise ValueError("give --duration in seconds")
        music = None
        if args.timeline:
            music = json.loads(args.timeline.read_text(encoding="utf-8"))
        elif args.bpm:
            music = constant_grid(args.bpm, duration, args.beats_per_bar, args.first_beat)
        sheet = build(presets[args.preset], duration, args.fps, music, args.preset)
    except (ValueError, OSError, KeyError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(sheet, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(markdown(sheet) if args.markdown else json.dumps(sheet, indent=1), end="" if args.markdown else "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
