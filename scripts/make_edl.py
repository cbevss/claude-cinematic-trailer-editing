#!/usr/bin/env python3
"""Write a CMX 3600 EDL from a trailer cut list.

One video track (V) and up to three audio tracks (channel A = audio 1, A2, A3).
Cuts and dissolves; black is reel BL; title cards are reel AX with a clip-name
comment. Record timecode starts at the cut list's record_start.

    python make_edl.py cutlist.json --out trailer.edl
    python make_edl.py cutlist.json --no-audio

An EDL carries none of: gain, fades, title text, position, or more than one video
track. Relink by reel and clip name, then rebuild those in the finishing system.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cutlist  # noqa: E402
import timecode as tc  # noqa: E402

CHANNELS = {"A1": "A", "A2": "A2", "A3": "A3"}
MAX_EVENTS = 999
BLACK = "BL"


def event_line(number: int, reel: str, channel: str, times: list[str], dissolve: int = 0) -> str:
    """Fixed columns: event(3), 2 spaces, reel(8), channel(5), transition(4), length(3), 4 timecodes."""
    transition = f"D    {dissolve:03d} " if dissolve else "C        "
    return f"{number:03d}  {reel:<8} {channel:<5} {transition}{' '.join(times)}"


class Source:
    """Reel, clip name and timecode conversion for one cut list entry."""

    def __init__(self, data: dict, media: str | None, name: str | None = None, reel: str = BLACK):
        entry = data["media"].get(media, {}) if media else {}
        self.reel = entry.get("reel", "AX") if media else reel
        self.name = name or (Path(entry["path"]).name if media else None)
        self.start = tc.timecode_to_frames(entry.get("start_tc", "00:00:00:00"), data["fps"],
                                           bool(data.get("drop_frame")))


def picture_source(data: dict, event: dict) -> tuple[Source, int]:
    """The source of a picture event and its first source frame."""
    if event["type"] == "clip":
        return Source(data, event["media"]), event["src_in"]
    if event["type"] == "title":
        if event.get("media"):
            return Source(data, event["media"]), 0
        words = " ".join(event["text"].split())
        return Source(data, None, name=f"TITLE {words}", reel="AX"), 0
    return Source(data, None), 0


def build_edl(data: dict, title: str | None = None, audio: bool = True, colon: bool = False) -> str:
    fps = data["fps"]
    drop = bool(data.get("drop_frame"))
    record_start = tc.timecode_to_frames(data.get("record_start", "01:00:00:00"), fps, drop)

    def stamp(frame: int) -> str:
        text = tc.frames_to_timecode(frame, fps, drop)
        return text.replace(";", ":") if colon else text

    def times(source: Source, src_in: int, src_out: int, rec_in: int, rec_out: int) -> list[str]:
        return [stamp(source.start + src_in), stamp(source.start + src_out),
                stamp(record_start + rec_in), stamp(record_start + rec_out)]

    events = cutlist.layout(data)
    # (record position, track order, lines builder)
    entries: list[tuple[int, int, list[tuple]]] = []
    for index, event in enumerate(events):
        source, src_in = picture_source(data, event)
        rec_in, rec_out = event["record_in"], event["record_out"]
        length = event["duration"]
        mix = cutlist.transition_frames(event)
        if not mix:
            entries.append((rec_in, 0, [("V", source, 0, times(source, src_in, src_in + length, rec_in, rec_out))]))
            continue
        # CMX dissolve: a zero-length cut on the outgoing source at the transition point,
        # then the D line on the incoming source, under the same event number.
        if index:
            previous = events[index - 1]
            out_source, out_in = picture_source(data, previous)
            out_point = out_in + previous["duration"]
        else:
            out_source, out_point = Source(data, None), 0
        entries.append((rec_in, 0, [
            ("V", out_source, 0, times(out_source, out_point, out_point, rec_in, rec_in)),
            ("V", source, mix, times(source, src_in, src_in + length, rec_in, rec_out)),
        ]))
    if audio:
        for item in data.get("audio", []):
            source = Source(data, item["media"])
            track = item.get("track", "A1")
            rec_in, src_in, length = item["record_in"], item["src_in"], item["duration"]
            entries.append((rec_in, int(track[1]), [
                (CHANNELS[track], source, 0, times(source, src_in, src_in + length, rec_in, rec_in + length))]))
    entries.sort(key=lambda item: (item[0], item[1]))
    if len(entries) > MAX_EVENTS:
        raise ValueError(f"{len(entries)} events; a CMX 3600 list holds {MAX_EVENTS}. Split it into reels.")

    name = title or data.get("title", "UNTITLED")
    lines = [f"TITLE: {name}", f"FCM: {'DROP FRAME' if drop else 'NON-DROP FRAME'}", ""]
    for number, (_, _, parts) in enumerate(entries, 1):
        for channel, source, mix, stamps in parts:
            lines.append(event_line(number, source.reel, channel, stamps, mix))
        if len(parts) == 2:
            if parts[0][1].name:
                lines.append(f"* FROM CLIP NAME: {parts[0][1].name}")
            if parts[1][1].name:
                lines.append(f"* TO CLIP NAME: {parts[1][1].name}")
        elif parts[0][1].name:
            lines.append(f"* FROM CLIP NAME: {parts[0][1].name}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write a CMX 3600 EDL from a trailer cut list.")
    parser.add_argument("cutlist", type=Path)
    parser.add_argument("--out", type=Path, help="EDL file to write (default: standard output)")
    parser.add_argument("--title", help="override the TITLE line")
    parser.add_argument("--no-audio", action="store_true", help="picture events only")
    parser.add_argument("--colon", action="store_true",
                        help="write ':' before the frames in drop-frame lists (FCM still says DROP FRAME)")
    args = parser.parse_args(argv)
    try:
        data = cutlist.load(args.cutlist)
        report = cutlist.validate(data)
        if report.errors:
            print("\n".join(f"ERROR  {line}" for line in report.errors), file=sys.stderr)
            return 1
        text = build_edl(data, args.title, not args.no_audio, args.colon)
    except (cutlist.CutListError, ValueError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="ascii", errors="replace", newline="\r\n")
        print(f"wrote {args.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
