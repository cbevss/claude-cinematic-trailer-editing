#!/usr/bin/env python3
"""Frame rates, frame positions and SMPTE timecode (non-drop and drop-frame).

Pure standard library. Every position is an integer frame number; seconds are only
used to place a frame from a musical time, always from the absolute time so that
rounding errors never accumulate.

    python timecode.py tc 1800 --fps 30000/1001 --drop
    python timecode.py frames "00:01:00;02" --fps 29.97 --drop
    python timecode.py at 12.5 --fps 23.976
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from fractions import Fraction

ALIASES = {
    "23.976": Fraction(24000, 1001),
    "23.98": Fraction(24000, 1001),
    "29.97": Fraction(30000, 1001),
    "59.94": Fraction(60000, 1001),
}
TC_RE = re.compile(r"(\d{2}):(\d{2}):(\d{2})([:;.])(\d{2})")


def parse_fps(value) -> Fraction:
    """Accept 24, "25", "24000/1001" or the common decimal names of NTSC rates."""
    text = str(value).strip()
    if text in ALIASES:
        return ALIASES[text]
    try:
        rate = Fraction(text)
    except (ValueError, ZeroDivisionError):
        raise ValueError(f"not a frame rate: {value!r} (use 24, 25, 30 or 24000/1001)") from None
    if rate <= 0 or rate > 240:
        raise ValueError(f"frame rate out of range: {value!r}")
    return rate


def nominal_rate(fps: Fraction) -> int:
    """Frames counted per timecode second: 24 for 23.976, 30 for 29.97."""
    return math.ceil(fps)


def dropped_per_minute(fps: Fraction) -> int:
    """Timecode labels skipped per minute in drop-frame. Only 29.97 and 59.94 have one."""
    if fps == Fraction(30000, 1001):
        return 2
    if fps == Fraction(60000, 1001):
        return 4
    raise ValueError(f"drop-frame timecode exists only for 29.97 and 59.94, not {fps}")


def frames_to_timecode(frame: int, fps, drop: bool = False) -> str:
    """Label for a zero-based frame number. Drop-frame labels use ';' before the frames."""
    rate = parse_fps(fps)
    if frame < 0:
        raise ValueError("frame numbers cannot be negative")
    base = nominal_rate(rate)
    number = int(frame)
    if drop:
        skip = dropped_per_minute(rate)
        per_minute = base * 60 - skip
        per_ten = base * 600 - skip * 9
        tens, rest = divmod(number, per_ten)
        number += skip * 9 * tens
        if rest > skip:
            number += skip * ((rest - skip) // per_minute)
    hours = number // (base * 3600) % 24
    minutes = number // (base * 60) % 60
    seconds = number // base % 60
    frames = number % base
    separator = ";" if drop else ":"
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}{separator}{frames:02d}"


def timecode_to_frames(timecode: str, fps, drop: bool = False) -> int:
    rate = parse_fps(fps)
    base = nominal_rate(rate)
    match = TC_RE.fullmatch(timecode.strip())
    if not match:
        raise ValueError(f"timecode must be HH:MM:SS:FF, got {timecode!r}")
    hours, minutes, seconds, _, frames = match.groups()
    hours, minutes, seconds, frames = int(hours), int(minutes), int(seconds), int(frames)
    if hours > 23 or minutes > 59 or seconds > 59 or frames >= base:
        raise ValueError(f"timecode field out of range for {base} fps: {timecode!r}")
    total = ((hours * 60 + minutes) * 60 + seconds) * base + frames
    if drop:
        skip = dropped_per_minute(rate)
        if seconds == 0 and frames < skip and minutes % 10:
            raise ValueError(f"{timecode!r} is a label that drop-frame timecode skips")
        all_minutes = hours * 60 + minutes
        total -= skip * (all_minutes - all_minutes // 10)
    return total


def seconds_to_frame(seconds: float, fps, rounding: str = "floor") -> int:
    """Frame for a time in seconds.

    floor gives the frame on screen at that instant, so a cut there changes picture on
    the sound or up to one frame before it, never after. Use it for picture cuts.
    """
    rate = parse_fps(fps)
    exact = float(seconds) * rate.numerator / rate.denominator
    if rounding == "floor":
        return math.floor(exact + 1e-6)
    if rounding == "nearest":
        return math.floor(exact + 0.5)
    if rounding == "ceil":
        return math.ceil(exact - 1e-6)
    raise ValueError(f"unknown rounding {rounding!r}")


def frame_to_seconds(frame: int, fps) -> float:
    rate = parse_fps(fps)
    return frame * rate.denominator / rate.numerator


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert between frames, seconds and SMPTE timecode.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, helptext in (("tc", "frame number to timecode"), ("frames", "timecode to frame number"),
                           ("at", "seconds to frame number")):
        command = sub.add_parser(name, help=helptext)
        command.add_argument("value")
        command.add_argument("--fps", required=True, help="24, 25, 30, 24000/1001, 29.97 ...")
        if name == "at":
            command.add_argument("--rounding", choices=("floor", "nearest", "ceil"), default="floor")
        else:
            command.add_argument("--drop", action="store_true", help="drop-frame (29.97 and 59.94 only)")
    args = parser.parse_args(argv)
    try:
        if args.command == "tc":
            print(frames_to_timecode(int(args.value), args.fps, args.drop))
        elif args.command == "frames":
            print(timecode_to_frames(args.value, args.fps, args.drop))
        else:
            print(seconds_to_frame(float(args.value), args.fps, args.rounding))
    except ValueError as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
