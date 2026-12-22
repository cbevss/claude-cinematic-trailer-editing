#!/usr/bin/env python3
"""Load, lay out and validate a trailer cut list (schema "trailer-cutlist/1").

A cut list is an ordered list of picture events (clip, title, black) plus placed
audio. Record positions are not stored: each event starts where the previous one
ends, so the picture track cannot have accidental gaps or overlaps. All durations
and source positions are integer frames at the timeline rate.

    python cutlist.py validate cutlist.json
    python cutlist.py validate cutlist.json --media-root out/media --probe
    python cutlist.py show cutlist.json

Exit codes: 0 no errors, 1 errors (or warnings with --strict), 2 unreadable input.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import timecode as tc  # noqa: E402

SCHEMA = "trailer-cutlist/1"
EVENT_TYPES = ("clip", "title", "black")
SYNC_MODES = ("beat", "off", "free")
AUDIO_TRACKS = ("A1", "A2", "A3")   # music, effects, lines
REEL_RE = re.compile(r"[A-Z0-9_]{1,8}")
MIN_SUBTITLE_SECONDS = 5 / 6   # Netflix minimum subtitle duration
TITLE_CPS = 15.0               # house rule: slower than the 20 cps subtitle ceiling
SHORT_SHOT_FRAMES = 6          # house rule: shorter shots read as flashes
MAX_FLASHES_PER_SECOND = 3     # WCAG 2.3.1
FLASH_FRAMES = 3               # a black event this short, between pictures, is a flash


class CutListError(ValueError):
    """The file cannot be read as a cut list at all."""


def load(path: Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as problem:
        raise CutListError(f"cannot read {path}: {problem.strerror}") from None
    except json.JSONDecodeError as problem:
        raise CutListError(f"{path} is not JSON: {problem}") from None
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise CutListError(f"{path}: expected an object with \"schema\": \"{SCHEMA}\"")
    for key in ("fps", "media", "events"):
        if key not in data:
            raise CutListError(f"{path}: missing \"{key}\"")
    if not isinstance(data["media"], dict) or not isinstance(data["events"], list):
        raise CutListError(f"{path}: \"media\" must be an object and \"events\" a list")
    try:
        tc.parse_fps(data["fps"])
    except ValueError as problem:
        raise CutListError(str(problem)) from None
    return data


def is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def transition_frames(event: dict) -> int:
    """Length of the dissolve into this event; 0 for a cut."""
    transition = event.get("transition_in") or {}
    return int(transition.get("frames", 0)) if transition.get("type") == "dissolve" else 0


def layout(data: dict) -> list[dict]:
    """Events with their record position added. Assumes durations are valid integers."""
    placed, position = [], 0
    for index, event in enumerate(data["events"]):
        placed.append({**event, "index": index, "record_in": position,
                       "record_out": position + event["duration"]})
        position += event["duration"]
    return placed


def total_frames(data: dict) -> int:
    return sum(e["duration"] for e in data["events"])


def reading_frames(text: str, fps) -> int:
    """Shortest comfortable hold for a title card, in frames (line breaks count as a space)."""
    seconds = max(MIN_SUBTITLE_SECONDS, len(" ".join(text.split())) / TITLE_CPS)
    return math.ceil(seconds * float(tc.parse_fps(fps)) - 1e-6)


def beat_times(grid: dict, end: float) -> list[float]:
    """Beat times from about 0 to past end.

    Uses the measured "beats" when the grid has them, else a constant tempo. Either is
    continued at the grid tempo before its first beat and after its last.
    """
    period = 60.0 / grid["bpm"]
    points = list(grid.get("beats") or [grid.get("offset_seconds", 0.0)])
    first, before = points[0], []
    while first - period * (len(before) + 1) > -1e-6:
        before.append(first - period * (len(before) + 1))
    last = points[-1]
    count = max(0, int((end - last) / period) + 2)
    return before[::-1] + points + [last + period * i for i in range(1, count + 1)]


def subdivide(points: list[float], parts: int) -> list[float]:
    fine = [a + (b - a) * i / parts for a, b in zip(points, points[1:]) for i in range(parts)]
    return fine + points[-1:]


def grid_points(data: dict, timeline: dict | None = None) -> list[float]:
    """Times in seconds that a "sync": "beat" cut may land on."""
    grid = data.get("grid") or {}
    end = tc.frame_to_seconds(total_frames(data), data["fps"]) + 1.0
    if timeline is not None:
        points = beat_times({"bpm": timeline["tempo"]["bpm"], "beats": [b["time"] for b in timeline["beats"]]}, end)
    elif grid.get("bpm"):
        points = beat_times(grid, end)
    else:
        return []
    return subdivide(points, int(grid.get("subdivision", 1)))


def beat_offset(frame: int, points: list[float], fps) -> int:
    """Signed distance in frames from the nearest grid frame. Positive means picture is late."""
    ideal = (tc.seconds_to_frame(p, fps, "floor") for p in points)
    best = min(ideal, key=lambda f: abs(frame - f))
    return frame - best


def media_path(entry: dict, root: Path) -> Path:
    return root / entry["path"]


def probe_media(path: Path, ffprobe: str = "ffprobe") -> dict:
    """Frame count, rate and audio duration of one file."""
    done = subprocess.run(
        [ffprobe, "-v", "error", "-count_packets", "-show_entries",
         "stream=codec_type,r_frame_rate,avg_frame_rate,nb_read_packets,duration,channels", "-of", "json", str(path)],
        capture_output=True, text=True)
    if done.returncode:
        raise CutListError(f"ffprobe failed on {path.name}: {done.stderr.strip()[-200:]}")
    info: dict = {}
    for stream in json.loads(done.stdout)["streams"]:
        if stream["codec_type"] == "video" and "frames" not in info:
            info["frames"] = int(stream["nb_read_packets"])
            info["rate"] = tc.parse_fps(stream["r_frame_rate"])
            top, bottom = (int(part) for part in stream["avg_frame_rate"].split("/"))
            info["average_rate"] = top / bottom if bottom else float(info["rate"])
        elif stream["codec_type"] == "audio" and "seconds" not in info:
            info["seconds"] = float(stream.get("duration", 0.0))
            info["channels"] = int(stream.get("channels", 2))
    return info


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, where: str, message: str) -> None:
        self.errors.append(f"{where}: {message}")

    def warn(self, where: str, message: str) -> None:
        self.warnings.append(f"{where}: {message}")


def label(event: dict, index: int) -> str:
    return str(event.get("id") or f"event {index + 1}")


def check_structure(data: dict, report: Report) -> bool:
    """Types and references. Returns False when later checks would be meaningless."""
    usable = True
    for key, entry in data["media"].items():
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            report.error(f"media {key}", "needs a \"path\"")
            usable = False
            continue
        reel = entry.get("reel", "AX")
        if not REEL_RE.fullmatch(str(reel)):
            report.error(f"media {key}", f"reel {reel!r} must be 1-8 of A-Z, 0-9 or _ (CMX 3600 reel field)")
        if "frames" in entry and (not is_int(entry["frames"]) or entry["frames"] < 1):
            report.error(f"media {key}", "\"frames\" must be a positive integer")
            usable = False
    if not data["events"]:
        report.error("events", "the list is empty")
        return False
    seen = set()
    for index, event in enumerate(data["events"]):
        where = label(event, index)
        if "id" in event:
            if event["id"] in seen:
                report.error(where, "duplicate id")
            seen.add(event["id"])
        kind = event.get("type")
        if kind not in EVENT_TYPES:
            report.error(where, f"type must be one of {', '.join(EVENT_TYPES)}")
            usable = False
            continue
        if not is_int(event.get("duration")) or event["duration"] < 1:
            report.error(where, "duration must be a whole number of frames, at least 1")
            usable = False
        if event.get("sync", "free") not in SYNC_MODES:
            report.error(where, f"sync must be one of {', '.join(SYNC_MODES)}")
        if kind == "clip":
            if event.get("media") not in data["media"]:
                report.error(where, f"unknown media {event.get('media')!r}")
                usable = False
            if not is_int(event.get("src_in")) or event["src_in"] < 0:
                report.error(where, "src_in must be a frame number, 0 or more")
                usable = False
        if kind == "title" and not str(event.get("text", "")).strip():
            report.error(where, "a title needs \"text\"")
            usable = False
        transition = event.get("transition_in")
        if transition and transition.get("type") != "cut":
            if transition.get("type") != "dissolve":
                report.error(where, "transition_in.type must be cut or dissolve")
            elif not is_int(transition.get("frames")) or not 1 <= transition["frames"] <= 999:
                report.error(where, "a dissolve needs \"frames\" from 1 to 999")
                usable = False
    for index, item in enumerate(data.get("audio", [])):
        where = f"audio {index + 1}"
        if item.get("media") not in data["media"]:
            report.error(where, f"unknown media {item.get('media')!r}")
            usable = False
        if item.get("track", "A1") not in AUDIO_TRACKS:
            report.error(where, "track must be A1, A2 or A3")
        for key in ("record_in", "src_in"):
            if not is_int(item.get(key)) or item[key] < 0:
                report.error(where, f"{key} must be a frame number, 0 or more")
                usable = False
        if not is_int(item.get("duration")) or item["duration"] < 1:
            report.error(where, "duration must be a whole number of frames, at least 1")
            usable = False
    return usable


def check_timing(data: dict, report: Report) -> None:
    fps = data["fps"]
    rate = tc.parse_fps(fps)
    events = layout(data)
    end = events[-1]["record_out"]
    drop = bool(data.get("drop_frame"))
    try:
        if drop:
            tc.dropped_per_minute(rate)
        tc.timecode_to_frames(data.get("record_start", "01:00:00:00"), rate, drop)
    except ValueError as problem:
        report.error("timeline", str(problem))
    for key, entry in data["media"].items():
        try:
            tc.timecode_to_frames(entry.get("start_tc", "00:00:00:00"), rate, drop)
        except ValueError as problem:
            report.error(f"media {key}", f"start_tc: {problem}")
    target = data.get("target_frames")
    if target is not None and end != target:
        report.error("timeline", f"runs {end} frames; target_frames is {target} ({end - target:+d})")

    for event in events:
        where = label(event, event["index"])
        mix = transition_frames(event)
        if mix > event["duration"]:
            report.error(where, f"dissolve of {mix} frames is longer than the event ({event['duration']})")
        if mix and event["index"]:
            outgoing = events[event["index"] - 1]
            if outgoing["type"] == "title":
                report.error(where, "dissolving out of a title is not supported; dissolve to black after it")
            if outgoing["type"] == "clip" and outgoing["media"] in data["media"]:
                frames = data["media"][outgoing["media"]].get("frames")
                need = outgoing["src_in"] + outgoing["duration"] + mix
                if frames is not None and need > frames:
                    report.error(where, f"dissolve needs {need - frames} more frame(s) of handle "
                                        f"after {label(outgoing, outgoing['index'])}")
        if event["type"] == "clip":
            frames = data["media"][event["media"]].get("frames")
            if frames is not None and event["src_in"] + event["duration"] > frames:
                report.error(where, f"reads to source frame {event['src_in'] + event['duration']} "
                                    f"but {event['media']} has {frames}")


def check_audio(data: dict, report: Report) -> None:
    end = total_frames(data)
    by_track: dict[str, list] = {}
    for index, item in enumerate(data.get("audio", [])):
        where = f"audio {index + 1}"
        stop = item["record_in"] + item["duration"]
        if stop > end:
            report.error(where, f"ends at frame {stop}, after the picture ends ({end})")
        if item.get("fade_in", 0) + item.get("fade_out", 0) > item["duration"]:
            report.error(where, "fades are longer than the clip")
        by_track.setdefault(item.get("track", "A1"), []).append((item["record_in"], stop, index))
    for track, spans in by_track.items():
        spans.sort()
        for (_, a_out, a), (b_in, _, b) in zip(spans, spans[1:]):
            if b_in < a_out:
                report.error(f"audio {b + 1}", f"overlaps audio {a + 1} on {track}")
    music = by_track.get("A1", [])
    for event in layout(data):
        if not event.get("stopdown"):
            continue
        overlap = sum(max(0, min(out, event["record_out"]) - max(start, event["record_in"]))
                      for start, out, _ in music)
        if overlap:
            report.error(label(event, event["index"]),
                         f"marked as a stop-down but music on A1 plays for {overlap} frame(s) of it")


def check_craft(data: dict, report: Report, timeline: dict | None = None) -> None:
    """House rules. These are warnings: a director may break any of them on purpose."""
    fps = data["fps"]
    rate = float(tc.parse_fps(fps))
    events = layout(data)
    points = grid_points(data, timeline)
    for event in events:
        where = label(event, event["index"])
        if event["type"] == "title":
            need = reading_frames(event["text"], fps) + transition_frames(event)
            if event["duration"] < need:
                report.warn(where, f"title holds {event['duration']} frames; reading it needs about {need}")
        if (event["type"] == "clip" and event["duration"] < SHORT_SHOT_FRAMES
                and event.get("section") != "micro-montage"):
            report.warn(where, f"{event['duration']}-frame shot outside a micro-montage reads as a mistake")
        if event.get("sync") == "beat" and event["record_in"]:   # frame 0 is a start, not a cut
            if not points:
                report.warn(where, "marked sync beat but the cut list has no grid or music timeline")
            else:
                offset = beat_offset(event["record_in"], points, fps)
                if offset > 0:
                    report.warn(where, f"picture is {offset} frame(s) after the beat")
                elif offset < -1:
                    report.warn(where, f"picture is {-offset} frames before the beat")
    flashes = [e["record_in"] for e in events[1:-1]
               if e["type"] == "black" and e["duration"] <= FLASH_FRAMES]
    window = math.ceil(rate)
    for first in flashes:
        count = sum(1 for f in flashes if first <= f < first + window)
        if count > MAX_FLASHES_PER_SECOND:
            report.warn("timeline", f"{count} black flashes within one second from frame {first}; "
                                    "more than three fails WCAG 2.3.1 unless small or dim")
            break
    if events and transition_frames(events[0]):
        report.warn(label(events[0], 0), "dissolve at frame 0: OpenTimelineIO's EDL reader rejects a list that "
                                         "starts with a transition; put a few black frames first")
    last = events[-1]
    if last["type"] == "clip" and not transition_frames(last):
        report.warn("timeline", "ends on live picture; end on black, a title card or a button with black after it")
    if not any(e["type"] == "title" for e in events):
        report.warn("timeline", "no title card: nothing names what is being sold")


def validate(data: dict, timeline: dict | None = None) -> Report:
    report = Report()
    if check_structure(data, report):
        check_timing(data, report)
        check_audio(data, report)
        check_craft(data, report, timeline)
    return report


def validate_probe(data: dict, root: Path, report: Report, ffprobe: str = "ffprobe") -> None:
    """Check files on disk: present, long enough and at the timeline rate."""
    if not shutil.which(ffprobe):
        report.error("probe", f"{ffprobe} not found; put FFmpeg on PATH")
        return
    rate = tc.parse_fps(data["fps"])
    info = {}
    for key, entry in data["media"].items():
        path = media_path(entry, root)
        if not path.is_file():
            report.error(f"media {key}", f"file not found: {entry['path']}")
            continue
        info[key] = probe_media(path, ffprobe)
        if "rate" in info[key] and info[key]["rate"] != rate:
            report.error(f"media {key}", f"is {info[key]['rate']} fps; conform it to {rate} first")
        elif abs(info[key].get("average_rate", float(rate)) / float(rate) - 1) > 0.005:
            report.error(f"media {key}", f"has a variable frame rate (average {info[key]['average_rate']:.2f}); "
                                         f"conform it to constant {rate} first, e.g. ffmpeg -vf fps={rate}")
        if "frames" in entry and info[key].get("frames", entry["frames"]) != entry["frames"]:
            report.error(f"media {key}", f"declares {entry['frames']} frames, file has {info[key]['frames']}")
    for index, event in enumerate(layout(data)):
        if event["type"] != "clip" or "frames" not in info.get(event["media"], {}):
            continue
        need = event["src_in"] + event["duration"]
        after = data["events"][index + 1] if index + 1 < len(data["events"]) else {}
        need += transition_frames(after)
        if need > info[event["media"]]["frames"]:
            report.error(label(event, index),
                         f"needs {need} source frames, {event['media']} has {info[event['media']]['frames']}")


def show(data: dict) -> str:
    fps = data["fps"]
    drop = bool(data.get("drop_frame"))
    start = tc.timecode_to_frames(data.get("record_start", "01:00:00:00"), fps, drop)
    lines = [f"{'id':<8}{'type':<7}{'record in':<13}{'frames':>6}{'seconds':>9}  content"]
    for event in layout(data):
        if event["type"] == "clip":
            content = f"{event['media']} @ {event['src_in']}"
        else:
            content = " ".join(str(event.get("text", "")).split())
        if transition_frames(event):
            content += f"  (dissolve {transition_frames(event)})"
        lines.append(f"{label(event, event['index']):<8}{event['type']:<7}"
                     f"{tc.frames_to_timecode(start + event['record_in'], fps, drop):<13}"
                     f"{event['duration']:>6}{tc.frame_to_seconds(event['duration'], fps):>9.2f}  {content}")
    frames = total_frames(data)
    pictures = sum(1 for e in data["events"] if e["type"] == "clip")
    shots = sorted(e["duration"] for e in data["events"] if e["type"] == "clip")
    median = shots[len(shots) // 2] if shots else 0
    lines.append(f"total {frames} frames = {tc.frame_to_seconds(frames, fps):.3f} s; "
                 f"{pictures} shots, median {median} frames")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate or print a trailer cut list.")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("validate", help="check structure, timing, audio and house rules")
    check.add_argument("cutlist", type=Path)
    check.add_argument("--timeline", type=Path, help="beat-timeline/1 JSON to check beat cuts against")
    check.add_argument("--probe", action="store_true", help="also check the media files with ffprobe")
    check.add_argument("--media-root", type=Path, help="folder media paths are relative to (default: cut list folder)")
    check.add_argument("--strict", action="store_true", help="exit 1 on warnings too")
    check.add_argument("--json", action="store_true")
    table = sub.add_parser("show", help="print record timecodes and durations")
    table.add_argument("cutlist", type=Path)
    args = parser.parse_args(argv)
    try:
        data = load(args.cutlist)
        if args.command == "show":
            report = Report()
            if not check_structure(data, report):
                print("\n".join(report.errors), file=sys.stderr)
                return 1
            print(show(data))
            return 0
        timeline = json.loads(args.timeline.read_text(encoding="utf-8")) if args.timeline else None
        report = validate(data, timeline)
        if args.probe and not report.errors:
            validate_probe(data, args.media_root or args.cutlist.parent, report)
    except (CutListError, ValueError, OSError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"errors": report.errors, "warnings": report.warnings}, indent=2))
    else:
        for line in report.errors:
            print(f"ERROR  {line}")
        for line in report.warnings:
            print(f"warn   {line}")
        print(f"{len(report.errors)} error(s), {len(report.warnings)} warning(s)")
    return 1 if report.errors or (args.strict and report.warnings) else 0


if __name__ == "__main__":
    sys.exit(main())
