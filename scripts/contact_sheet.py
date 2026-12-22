#!/usr/bin/env python3
"""One image of a rendered cut: a frame from every event, a timeline and the waveform.

For review without playing the file: title spelling, a repeated shot, a black hole,
rhythm of the event widths and whether the stop-down is really silent.

    python contact_sheet.py cutlist.json out/trailer.mp4 --out out/sheet.jpg

Needs Pillow and FFmpeg.
"""
from __future__ import annotations

import argparse
import array
import io
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cutlist  # noqa: E402
import timecode as tc  # noqa: E402

COLOURS = [(209, 73, 91), (237, 174, 73), (0, 121, 140), (48, 99, 142), (138, 99, 210), (90, 140, 70)]


def frame_image(ffmpeg: str, video: Path, frame: int, fps, width: int):
    from PIL import Image
    seconds = tc.frame_to_seconds(frame, fps) + 0.25 / float(tc.parse_fps(fps))
    done = subprocess.run([ffmpeg, "-v", "error", "-ss", f"{max(0.0, seconds - 0.5 / float(tc.parse_fps(fps))):.6f}",
                           "-i", str(video), "-frames:v", "1", "-vf", f"scale={width}:-2",
                           "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True)
    if done.returncode or not done.stdout:
        raise ValueError(f"could not read frame {frame} from {video.name}")
    return Image.open(io.BytesIO(done.stdout)).convert("RGB")


def audio_peaks(ffmpeg: str, video: Path, bins: int) -> list[float]:
    done = subprocess.run([ffmpeg, "-v", "error", "-i", str(video), "-map", "0:a:0", "-ac", "1",
                           "-ar", "8000", "-f", "s16le", "-"], capture_output=True)
    if done.returncode:
        return [0.0] * bins
    samples = array.array("h")
    samples.frombytes(done.stdout[:len(done.stdout) // 2 * 2])
    if sys.byteorder == "big":
        samples.byteswap()
    size = max(1, len(samples) // bins)
    return [max((abs(v) for v in samples[i * size:(i + 1) * size]), default=0) / 32768 for i in range(bins)]


def build(data: dict, video: Path, out: Path, ffmpeg: str = "ffmpeg", width: int = 960,
          columns: int = 6) -> None:
    from PIL import Image, ImageDraw, ImageFont
    events = cutlist.layout(data)
    fps = data["fps"]
    total = cutlist.total_frames(data)
    cell = width // columns
    aspect = data.get("resolution", [16, 9])
    thumb_h = round(cell * aspect[1] / aspect[0] / 2) * 2
    label_h = 30
    rows = (len(events) + columns - 1) // columns
    strip_top = 34 + rows * (thumb_h + label_h)
    sheet = Image.new("RGB", (width, strip_top + 112), (18, 18, 20))
    draw = ImageDraw.Draw(sheet)
    small, head = ImageFont.load_default(11), ImageFont.load_default(15)
    seconds = tc.frame_to_seconds(total, fps)
    draw.text((8, 8), f"{data.get('title', 'CUT')}   {total} frames, {seconds:.2f} s at {fps} fps   "
                      f"{len(events)} picture events", font=head, fill=(235, 235, 235))
    names: list[str] = []
    for event in events:
        if event.get("section", "") not in names:
            names.append(event.get("section", ""))
    start = tc.timecode_to_frames(data.get("record_start", "01:00:00:00"), fps, bool(data.get("drop_frame")))
    for i, event in enumerate(events):
        x, y = (i % columns) * cell, 34 + (i // columns) * (thumb_h + label_h)
        frame = event["record_in"] + max(event["duration"] // 2, cutlist.transition_frames(event) // 2)
        image = frame_image(ffmpeg, video, min(frame, total - 1), fps, cell - 4)
        sheet.paste(image.resize((cell - 4, thumb_h)), (x + 2, y))
        colour = COLOURS[names.index(event.get("section", "")) % len(COLOURS)]
        draw.rectangle([x + 2, y + thumb_h, x + cell - 3, y + thumb_h + 3], fill=colour)
        stamp = tc.frames_to_timecode(start + event["record_in"], fps, bool(data.get("drop_frame")))
        draw.text((x + 3, y + thumb_h + 5), f"{event.get('id', i + 1)}  {stamp}", font=small, fill=(220, 220, 220))
        draw.text((x + 3, y + thumb_h + 17), f"{event.get('section', '')}  {event['duration']}f",
                  font=small, fill=(150, 150, 155))
    inner = width - 16
    scale = inner / total
    for event in events:
        left, right = 8 + event["record_in"] * scale, 8 + event["record_out"] * scale
        colour = COLOURS[names.index(event.get("section", "")) % len(COLOURS)]
        if event["type"] == "black":
            colour = (60, 60, 64)
        draw.rectangle([left, strip_top + 6, max(left, right - 1.5), strip_top + 30], fill=colour)
    for x, peak in enumerate(audio_peaks(ffmpeg, video, inner)):
        half = max(0.5, peak * 34)
        draw.line([(8 + x, strip_top + 72 - half), (8 + x, strip_top + 72 + half)], fill=(170, 190, 210))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=88)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Contact sheet and timeline of a rendered cut.")
    parser.add_argument("cutlist", type=Path)
    parser.add_argument("video", type=Path)
    parser.add_argument("--out", type=Path, required=True, help=".jpg or .png")
    parser.add_argument("--columns", type=int, default=6)
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--ffmpeg", default=os.environ.get("FFMPEG", "ffmpeg"))
    args = parser.parse_args(argv)
    if not shutil.which(args.ffmpeg):
        print(f"error: {args.ffmpeg} not found; put FFmpeg on PATH or set FFMPEG", file=sys.stderr)
        return 2
    try:
        build(cutlist.load(args.cutlist), args.video, args.out, args.ffmpeg, args.width, args.columns)
    except ImportError:
        print("error: Pillow is required: python -m pip install pillow", file=sys.stderr)
        return 2
    except (cutlist.CutListError, ValueError, OSError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
