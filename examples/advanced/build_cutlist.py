#!/usr/bin/env python3
"""Build a 29.97 drop-frame teaser: micro-montage, held stop-down, riser into the title.

Positions are written in beats and converted to frames from absolute time, so the
non-integer frames-per-beat at 29.97 fps (18 to 17.98 per beat at 100 bpm) never
accumulates into drift.

    python examples/advanced/build_cutlist.py --out-dir out/advanced
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import cutlist  # noqa: E402
import draft_cutlist  # noqa: E402
import timecode as tc  # noqa: E402

FPS = "30000/1001"
BPM = 100
BEAT = 60.0 / BPM
CLIPS = 12
CLIP_FRAMES = 180


def frame(beat: float) -> int:
    return tc.seconds_to_frame(beat * BEAT, FPS)


def media_spec() -> dict:
    return {"fps": FPS, "size": [640, 360],
            "clips": [{"name": f"shot{i:02d}", "frames": CLIP_FRAMES} for i in range(1, CLIPS + 1)],
            "music": {"name": "cue", "bpm": BPM, "beats_per_bar": 4, "sections": [
                {"label": "intro", "bars": 2, "layers": ["drone"]},
                {"label": "build", "bars": 3, "layers": ["drone", "pulse", "riser"]},
                {"label": "stopdown", "bars": 1, "layers": []},
                {"label": "climax", "bars": 1.5, "layers": ["drone", "pulse", "drums", "hit"]},
                {"label": "tail", "bars": 1.5, "layers": ["boom"]}]},
            "effects": ["hit", "riser"]}


def cut_list() -> dict:
    media = {f"s{i:02d}": {"path": f"shot{i:02d}.mp4", "reel": f"B{i:03d}", "frames": CLIP_FRAMES,
                           "code": i} for i in range(1, CLIPS + 1)}
    media.update(music={"path": "cue.wav", "reel": "MUSIC"}, hit={"path": "hit.wav", "reel": "SFX"},
                 riser={"path": "riser.wav", "reel": "SFX"})
    events: list[dict] = []

    def add(start_beat: float, end_beat: float, section: str, **fields) -> None:
        event = {"id": f"e{len(events) + 1:02d}", "type": "clip", "duration": frame(end_beat) - frame(start_beat),
                 "section": section, "sync": "beat", **fields}
        events.append(event)

    # cold open: two one-bar shots, up from black and dissolved together
    # one beat of black first: a list that starts on a transition is rejected by some EDL readers
    events.append({"id": "e01", "type": "black", "duration": frame(1), "section": "cold-open"})
    add(1, 4, "cold-open", media="s01", src_in=20, transition_in={"type": "dissolve", "frames": 15})
    add(4, 8, "cold-open", media="s02", src_in=30, transition_in={"type": "dissolve", "frames": 12})
    # build: shot length halves
    for i, (a, b) in enumerate([(8, 10), (10, 12), (12, 14), (14, 15), (15, 16), (16, 17), (17, 18)]):
        add(a, b, "build", media=f"s{3 + i:02d}", src_in=10 + i)
    add(18, 20, "build", media="s10", src_in=40)
    # stop-down: the picture holds on one shot while the music is gone
    add(20, 24, "stopdown", media="s11", src_in=12, stopdown=True)
    # micro-montage: quarter-beat slots (4 or 5 frames); every fourth slot is black
    for i in range(8):
        start, end = 24 + i * 0.25, 24.25 + i * 0.25
        if i % 4 == 3:
            events.append({"id": f"e{len(events) + 1:02d}", "type": "black",
                           "duration": frame(end) - frame(start), "section": "micro-montage"})
        else:
            add(start, end, "micro-montage", media=f"s{1 + (i * 5) % CLIPS:02d}", src_in=90 + i * 4, sync="free")
    add(26, 28, "climax", media="s12", src_in=50)
    add(28, 30, "climax", media="s08", src_in=100)
    events.append({"id": f"e{len(events) + 1:02d}", "type": "title", "text": "HALFLIGHT\n14 MARCH",
                   "duration": frame(33) - frame(30), "section": "title", "sync": "beat"})
    add(33, 35, "button", media="s05", src_in=60, sync="free")
    events.append({"id": f"e{len(events) + 1:02d}", "type": "black", "duration": frame(36) - frame(35),
                   "section": "black"})

    total = frame(36)
    stop_in, stop_out = frame(20), frame(24)
    riser = tc.seconds_to_frame(2.0, FPS)
    audio = [
        {"media": "music", "track": "A1", "record_in": 0, "src_in": 0, "duration": stop_in, "fade_out": 1},
        {"media": "music", "track": "A1", "record_in": stop_out, "src_in": stop_out,
         "duration": total - stop_out, "fade_out": 15},
        {"media": "riser", "track": "A2", "record_in": stop_in - riser, "src_in": 0, "duration": riser,
         "gain_db": -6},
        {"media": "hit", "track": "A2", "record_in": frame(30), "src_in": 0, "duration": 29},
    ]
    return {"schema": cutlist.SCHEMA, "title": "HALFLIGHT TEASER DF", "fps": FPS, "drop_frame": True,
            "resolution": [640, 360], "record_start": "01:00:55;00", "target_frames": total,
            "grid": {"bpm": BPM, "offset_seconds": 0, "beats_per_bar": 4, "subdivision": 4},
            "media": media, "events": events, "audio": audio}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the advanced example's media spec and cut list.")
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "media-spec.json").write_text(json.dumps(media_spec(), indent=1) + "\n", encoding="utf-8",
                                                  newline="\n")
    data = cut_list()
    (args.out_dir / "cutlist.json").write_text(draft_cutlist.dumps(data), encoding="utf-8", newline="\n")
    report = cutlist.validate(data)
    for line in report.errors + report.warnings:
        print(line)
    print(f"wrote {len(data['events'])} events, {data['target_frames']} frames to {args.out_dir.name}/")
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
