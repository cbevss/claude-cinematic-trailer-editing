#!/usr/bin/env python3
"""Turn a beat sheet and a list of selects into a first-draft cut list.

Cuts fall on half beats, shot length follows each section's target from start to
end, the music is silent through stop-downs, and effects are placed on section
edges. It is a draft to be re-cut by eye, not a finished trailer: it knows nothing
about what is in the pictures beyond the role you gave each select.

    python draft_cutlist.py sheet.json selects.json --out cutlist.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cutlist  # noqa: E402
import timecode as tc  # noqa: E402


class Selects:
    """Hands out source ranges by role, never using the same frame twice."""

    def __init__(self, selects: list[dict]):
        self.items = [{**s, "cursor": s["in"]} for s in selects]
        self.turn: dict[str, int] = {}

    def take(self, role: str, frames: int) -> tuple[str, int]:
        pool = [s for s in self.items if role in s["role"]]
        for step in range(len(pool)):
            index = (self.turn.get(role, 0) + step) % len(pool)
            item = pool[index]
            if item["out"] - item["cursor"] >= frames:
                start = item["cursor"]
                item["cursor"] += frames
                self.turn[role] = index + 1
                return item["media"], start
        left = max((s["out"] - s["cursor"] for s in pool), default=0)
        raise ValueError(f"not enough material for role {role!r}: need {frames} frames in one piece, "
                         f"longest left is {left}. Add selects.")


def cut_times(start: float, end: float, shot: list[float], points: list[float] | None = None) -> list[float]:
    """Edges of the shots between start and end; lengths glide from shot[0] to shot[1].

    With points (the half beats of the music, ascending), every edge between start and
    end is one of them, so cuts follow the played beats even if the tempo moves.
    """
    times = [start]
    while times[-1] < end - 1e-6:
        now = times[-1]
        progress = (now - start) / (end - start)
        length = shot[0] + (shot[1] - shot[0]) * progress
        following = now + length
        if points:
            later = [p for p in points if p > now + 0.02]
            following = min(later, key=lambda p: (round(abs(p - following), 6), -p)) if later else end
            length = following - now
        # do not leave a sliver at the end of the section
        if end - following < length * 0.5:
            following = end
        times.append(min(following, end))
    return times


def draft(sheet: dict, selects: dict) -> dict:
    fps = tc.parse_fps(sheet["fps"])
    if tc.parse_fps(selects["fps"]) != fps:
        raise ValueError(f"selects are {selects['fps']} fps, the beat sheet is {sheet['fps']}")
    bank = Selects(selects["selects"])
    grid = sheet.get("grid")
    points = cutlist.subdivide(cutlist.beat_times(grid, sheet["duration_seconds"]), 2) if grid else None
    events: list[dict] = []
    stops: list[tuple[int, int]] = []
    starts: dict[str, int] = {}

    def add(event: dict) -> None:
        events.append({"id": f"e{len(events) + 1:02d}", **event})

    for section in sheet["sections"]:
        name, first, last = section["name"], section["start_frame"], section["end_frame"]
        starts[name] = first
        length = last - first
        if section["kind"] == "title":
            text = selects.get("cards", {}).get(name)
            if not text:
                raise ValueError(f"selects.cards needs text for section {name!r}")
            add({"type": "title", "text": text, "duration": length, "section": name, "sync": "beat"})
        elif section["kind"] == "black":
            add({"type": "black", "duration": length, "section": name})
        elif section["kind"] == "stopdown":
            held = [s for s in bank.items if "stopdown" in s["role"]]
            stops.append((first, last))
            event = {"type": "black", "duration": length, "section": name, "stopdown": True, "sync": "beat"}
            if held:
                media, src_in = bank.take("stopdown", length)
                event.update(type="clip", media=media, src_in=src_in)
            add(event)
        else:
            start, end = section["start_seconds"], section["end_seconds"]
            # shots are laid on the music's own half beats, then floored to frames
            edges = cut_times(start, end, section["shot_seconds"], points)
            frames = [tc.seconds_to_frame(t, fps) for t in edges]
            frames[0], frames[-1] = first, last
            for a, b in zip(frames, frames[1:]):
                if b <= a:
                    continue
                media, src_in = bank.take(name, b - a)
                add({"type": "clip", "media": media, "src_in": src_in, "duration": b - a,
                     "section": name, "sync": "beat"})

    audio = []
    total = sheet["duration_frames"]
    music = selects.get("music")
    if music:
        position = 0
        for stop_in, stop_out in stops + [(total, total)]:
            if stop_in > position:
                # record position equals source position: the cue keeps its own time
                audio.append({"media": music, "track": "A1", "record_in": position, "src_in": position,
                              "duration": stop_in - position, "fade_out": 1})
            position = stop_out
    for effect in selects.get("effects", []):
        length = effect["frames"]
        if "at" in effect and effect["at"] in starts:
            record = starts[effect["at"]]
        elif "ending_at" in effect and effect["ending_at"] in starts:
            record = starts[effect["ending_at"]] - length
        else:
            raise ValueError(f"effect {effect['media']!r} needs \"at\" or \"ending_at\" naming a section")
        src_in = max(0, -record)
        record = max(0, record)
        audio.append({"media": effect["media"], "track": "A2", "record_in": record, "src_in": src_in,
                      "duration": min(length - src_in, total - record), "gain_db": effect.get("gain_db", 0)})
    audio.sort(key=lambda a: (a["track"], a["record_in"]))

    data = {"schema": cutlist.SCHEMA, "title": selects.get("title", "DRAFT"), "fps": sheet["fps"],
            "resolution": selects.get("resolution", [1920, 1080]), "record_start": "01:00:00:00",
            "target_frames": total, "media": selects["media"], "events": events, "audio": audio}
    if grid:
        data["grid"] = {**grid, "subdivision": 2}
    return data


def dumps(data: dict) -> str:
    """JSON with one event per line, so a cut list diffs and edits well."""
    compact = lambda value: json.dumps(value, ensure_ascii=False)  # noqa: E731
    parts = []
    for key, value in data.items():
        if key in ("events", "audio"):
            body = ",\n".join(f"  {compact(item)}" for item in value)
            parts.append(f' "{key}": [\n{body}\n ]' if value else f' "{key}": []')
        elif key == "media":
            body = ",\n".join(f"  {compact(k)}: {compact(v)}" for k, v in value.items())
            parts.append(f' "media": {{\n{body}\n }}')
        else:
            parts.append(f" {compact(key)}: {compact(value)}")
    return "{\n" + ",\n".join(parts) + "\n}\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Draft a cut list from a beat sheet and selects.")
    parser.add_argument("beatsheet", type=Path)
    parser.add_argument("selects", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        sheet = json.loads(args.beatsheet.read_text(encoding="utf-8"))
        selects = json.loads(args.selects.read_text(encoding="utf-8"))
        data = draft(sheet, selects)
    except (ValueError, OSError, KeyError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    report = cutlist.validate(data)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(dumps(data), encoding="utf-8", newline="\n")
    for line in report.errors:
        print(f"ERROR  {line}")
    for line in report.warnings:
        print(f"warn   {line}")
    print(f"wrote {args.out}: {len(data['events'])} events, {data['target_frames']} frames")
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
