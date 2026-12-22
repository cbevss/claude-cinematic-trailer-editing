#!/usr/bin/env python3
"""Write an FFmpeg concat-demuxer script ("ffconcat version 1.0") from a cut list.

inpoint mode (default) points straight at the source files with inpoint/outpoint.
It is frame-accurate only for intra-only sources (every frame a keyframe) and only
for straight cuts between clips. The script refuses anything else.

segments mode lists one pre-rendered file per picture event (000.mp4, 001.mp4 ...),
as written by render_assembly.py. It works for any source, title, black or dissolve.

    python make_concat.py cutlist.json --media-root out/media --out out/cut.ffconcat
    ffmpeg -f concat -safe 0 -i out/cut.ffconcat -c:v libx264 -crf 18 out/cut.mp4
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cutlist  # noqa: E402
import timecode as tc  # noqa: E402

HEADER = "ffconcat version 1.0"


def quote(path: str) -> str:
    """Quote a path for an ffconcat line (forward slashes, ' written as '\\'')."""
    return "'" + path.replace("\\", "/").replace("'", "'\\''") + "'"


def seconds(frame: Fraction, fps: Fraction) -> str:
    """Microseconds, rounded up: a seek a fraction of a microsecond early would land one frame back."""
    micro = math.ceil(frame / fps * 1_000_000)
    return f"{micro // 1_000_000}.{micro % 1_000_000:06d}"


def inpoint_script(data: dict, root: Path, out_dir: Path) -> str:
    fps = tc.parse_fps(data["fps"])
    half = Fraction(1, 2)
    lines = [HEADER]
    for index, event in enumerate(data["events"]):
        name = cutlist.label(event, index)
        if event["type"] != "clip":
            raise ValueError(f"{name}: inpoint mode handles clips only; render segments for titles and black")
        if cutlist.transition_frames(event):
            raise ValueError(f"{name}: the concat demuxer cannot dissolve; render segments")
        path = (root / data["media"][event["media"]]["path"]).resolve()
        relative = os.path.relpath(path, out_dir.resolve())
        src_in, src_out = event["src_in"], event["src_in"] + event["duration"]
        # outpoint is exclusive and compared with decode timestamps, so it is aimed half a
        # frame before the first unwanted frame; inpoint sits on the first wanted frame.
        lines += [f"file {quote(relative)}",
                  f"inpoint {seconds(Fraction(src_in), fps)}",
                  f"outpoint {seconds(Fraction(src_out) - half, fps)}",
                  f"duration {seconds(Fraction(event['duration']), fps)}"]
    return "\n".join(lines) + "\n"


def segments_script(data: dict, names: list[str]) -> str:
    """names: one file per picture event, relative to the script, in order."""
    fps = tc.parse_fps(data["fps"])
    if len(names) != len(data["events"]):
        raise ValueError(f"{len(names)} segment files for {len(data['events'])} events")
    lines = [HEADER]
    for name, event in zip(names, data["events"]):
        lines += [f"file {quote(name)}", f"duration {seconds(Fraction(event['duration']), fps)}"]
    return "\n".join(lines) + "\n"


def non_keyframes(path: Path, ffprobe: str = "ffprobe") -> int:
    """How many video packets are not keyframes. 0 means intra-only."""
    done = subprocess.run([ffprobe, "-v", "error", "-select_streams", "v:0",
                           "-show_entries", "packet=flags", "-of", "json", str(path)],
                          capture_output=True, text=True)
    if done.returncode:
        raise ValueError(f"ffprobe failed on {path.name}")
    return sum(1 for packet in json.loads(done.stdout)["packets"] if "K" not in packet["flags"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write an ffconcat script from a trailer cut list.")
    parser.add_argument("cutlist", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", choices=("inpoint", "segments"), default="inpoint")
    parser.add_argument("--media-root", type=Path, help="folder media paths are relative to")
    parser.add_argument("--segments", type=Path, help="segments mode: folder holding 000.mp4, 001.mp4 ...")
    parser.add_argument("--allow-long-gop", action="store_true",
                        help="inpoint mode: write the script even for inter-frame sources (cuts will be wrong)")
    args = parser.parse_args(argv)
    try:
        data = cutlist.load(args.cutlist)
        report = cutlist.validate(data)
        if report.errors:
            print("\n".join(f"ERROR  {line}" for line in report.errors), file=sys.stderr)
            return 1
        root = args.media_root or args.cutlist.parent
        out_dir = args.out.parent
        out_dir.mkdir(parents=True, exist_ok=True)
        if args.mode == "segments":
            if not args.segments:
                parser.error("segments mode needs --segments DIR")
            files = [args.segments / f"{i:03d}.mp4" for i in range(len(data["events"]))]
            missing = [f.name for f in files if not f.is_file()]
            if missing:
                raise ValueError(f"missing segment files: {', '.join(missing[:5])}")
            text = segments_script(data, [os.path.relpath(f, out_dir) for f in files])
        else:
            text = inpoint_script(data, root, out_dir)
            if shutil.which("ffprobe"):
                for key in sorted({e["media"] for e in data["events"]}):
                    count = non_keyframes(root / data["media"][key]["path"])
                    if count and not args.allow_long_gop:
                        raise ValueError(f"media {key} has {count} non-keyframes; inpoint would not be "
                                         "frame-accurate. Use render_assembly.py, or transcode to intra-only "
                                         "(-c:v libx264 -g 1, ProRes or DNxHR).")
            else:
                print("warning: ffprobe not found; sources were not checked for intra-only coding",
                      file=sys.stderr)
    except (cutlist.CutListError, ValueError, OSError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    args.out.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
