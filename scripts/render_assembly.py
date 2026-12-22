#!/usr/bin/env python3
"""Render a trailer cut list to a review MP4 with FFmpeg.

Each picture event becomes a lossless intra-only segment of exactly its length
(trim by frame number, so long-GOP sources are cut accurately), the segments are
joined with the concat demuxer, and the audio events are mixed to the sample.

    python render_assembly.py cutlist.json --media-root out/media --out out/trailer.mp4
    python render_assembly.py cutlist.json --out out/trailer.mp4 --loudness -23 --verify-codes

Sources must already be at the timeline frame rate. Titles need Pillow.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cutlist  # noqa: E402
import make_concat  # noqa: E402
import timecode as tc  # noqa: E402

SAMPLE_RATE = 48000


class RenderError(RuntimeError):
    pass


def run(command: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    done = subprocess.run(command, capture_output=True, cwd=cwd)
    if done.returncode:
        tail = done.stderr.decode("utf-8", "replace").strip().splitlines()[-6:]
        raise RenderError("FFmpeg failed:\n  " + "\n  ".join(tail))
    return done


def ffprobe_beside(ffmpeg: str) -> str:
    """ffprobe from the same folder as an ffmpeg given by path, otherwise from PATH."""
    folder, name = os.path.split(ffmpeg)
    return os.path.join(folder, name.replace("ffmpeg", "ffprobe")) if folder else "ffprobe"


def samples_at(frame: int, fps) -> int:
    rate = tc.parse_fps(fps)
    return int(frame * SAMPLE_RATE * rate.denominator / rate.numerator + 0.5)


def title_card(path: Path, text: str, size, font: str | None = None) -> None:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        raise RenderError("title events need Pillow: python -m pip install pillow") from None
    width, height = size
    image = Image.new("RGB", (width, height), (0, 0, 0))
    draw = ImageDraw.Draw(image)
    lines = text.split("\n")
    points = max(12, height // 9)
    while True:
        face = ImageFont.truetype(font, points) if font else ImageFont.load_default(points)
        widest = max(draw.textlength(line, font=face) for line in lines)
        if widest <= width * 0.8 or points <= 12:   # keep inside the 80 per cent title-safe width
            break
        points -= 2
    leading = int(points * 1.35)
    top = (height - leading * len(lines)) // 2
    for i, line in enumerate(lines):
        draw.text((width / 2, top + i * leading + leading / 2), line, font=face, fill=(238, 238, 238), anchor="mm")
    image.save(path)


class Renderer:
    def __init__(self, data: dict, root: Path, work: Path, ffmpeg: str, font: str | None = None):
        self.data, self.root, self.work, self.ffmpeg, self.font = data, root, work, ffmpeg, font
        self.fps = tc.parse_fps(data["fps"])
        self.rate = f"{self.fps.numerator}/{self.fps.denominator}"
        self.size = data.get("resolution", [1920, 1080])

    def fit(self, label_in: str, label_out: str, first: int, count: int) -> str:
        """Trim exactly count frames from frame first, then fit the timeline raster."""
        width, height = self.size
        return (f"[{label_in}]trim=start_frame={first}:end_frame={first + count},setpts=PTS-STARTPTS,"
                f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p,"
                f"settb={self.fps.denominator}/{self.fps.numerator},setpts=N[{label_out}]")

    def source(self, event: dict | None, count: int, tail: bool, inputs: list, index: int):
        """Add the input for one side of an event. Returns (input number, first frame)."""
        number = sum(1 for item in inputs if item == "-i")
        width, height = self.size
        if event is None or event["type"] == "black":
            inputs += ["-f", "lavfi", "-i", f"color=c=black:s={width}x{height}:r={self.rate}"]
            return number, 0
        if event["type"] == "title":
            card = self.work / f"title{index:03d}.png"
            title_card(card, event["text"], self.size, self.font)
            inputs += ["-loop", "1", "-framerate", self.rate, "-i", str(card)]
            return number, 0
        inputs += ["-i", str(self.root / self.data["media"][event["media"]]["path"])]
        return number, event["src_in"] + (event["duration"] if tail else 0)

    def segment(self, index: int) -> Path:
        events = self.data["events"]
        event = events[index]
        out = self.work / f"{index:03d}.mp4"
        inputs: list[str] = []
        mix = cutlist.transition_frames(event)
        number, first = self.source(event, event["duration"], False, inputs, index)
        graph = [self.fit(f"{number}:v", "b", first, event["duration"])]
        final = "[b]"
        if mix:
            previous = events[index - 1] if index else None
            number, first = self.source(previous, mix, True, inputs, index - 1)
            graph.append(self.fit(f"{number}:v", "a", first, mix))
            graph.append(f"[a][b]xfade=transition=fade:duration={mix / float(self.fps):.6f}:offset=0[v]")
            final = "[v]"
        run([self.ffmpeg, "-v", "error", "-y", *inputs, "-filter_complex", ";".join(graph), "-map", final,
             "-frames:v", str(event["duration"]), "-r", self.rate,
             "-c:v", "libx264", "-preset", "veryfast", "-qp", "0", "-g", "1", "-bf", "0",
             "-video_track_timescale", str(self.fps.numerator * (1 if self.fps.denominator > 1 else 1000)),
             str(out)])
        return out

    def mix_audio(self) -> Path:
        out = self.work / "mix.wav"
        total = samples_at(cutlist.total_frames(self.data), self.fps)
        inputs = ["-f", "lavfi", "-i", f"anullsrc=r={SAMPLE_RATE}:cl=stereo"]
        graph = [f"[0:a]atrim=end_sample={total}[base]"]
        labels = ["[base]"]
        probe = ffprobe_beside(self.ffmpeg)
        for i, item in enumerate(self.data.get("audio", []), 1):
            path = self.root / self.data["media"][item["media"]]["path"]
            inputs += ["-i", str(path)]
            # a plain mono to stereo conversion in FFmpeg lowers the level by 3 dB; copy the channel instead
            mono = cutlist.probe_media(path, probe).get("channels") == 1
            stereo = "pan=stereo|c0=c0|c1=c0" if mono else "aformat=channel_layouts=stereo"
            start = samples_at(item["src_in"], self.fps)
            record = samples_at(item["record_in"], self.fps)
            length = samples_at(item["record_in"] + item["duration"], self.fps) - record
            chain = [f"[{i}:a]aresample={SAMPLE_RATE}", stereo,
                     f"atrim=start_sample={start}:end_sample={start + length}", "asetpts=PTS-STARTPTS"]
            if item.get("gain_db"):
                chain.append(f"volume={item['gain_db']}dB")
            if item.get("fade_in"):
                chain.append(f"afade=t=in:ns={samples_at(item['fade_in'], self.fps)}")
            elif start:
                chain.append("afade=t=in:ns=96")   # entering mid-file: 2 ms against a click
            fade = samples_at(item.get("fade_out", 0), self.fps)
            if fade:
                chain.append(f"afade=t=out:ss={length - fade}:ns={fade}")
            else:
                chain.append(f"afade=t=out:ss={max(0, length - 96)}:ns=96")   # 2 ms: no click at the edit
            chain.append(f"adelay={record}S:all=1")
            graph.append(",".join(chain) + f"[a{i}]")
            labels.append(f"[a{i}]")
        graph.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0[mix]")
        run([self.ffmpeg, "-v", "error", "-y", *inputs, "-filter_complex", ";".join(graph), "-map", "[mix]",
             "-c:a", "pcm_s24le", "-ar", str(SAMPLE_RATE), str(out)])
        return out


def measure_loudness(ffmpeg: str, path: Path) -> dict:
    """Integrated, maximum short-term and true peak, from FFmpeg's ebur128 filter."""
    done = run([ffmpeg, "-hide_banner", "-nostats", "-i", str(path), "-af",
                "ebur128=peak=true:framelog=info", "-f", "null", "-"])
    log = done.stderr.decode("utf-8", "replace")
    summary = log[log.rindex("Summary:"):]
    integrated = float(re.search(r"I:\s+(-?[\d.]+) LUFS", summary).group(1))
    peak = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", summary)
    short = [float(v) for v in re.findall(r"\sS:\s*(-?[\d.]+)", log[:log.rindex("Summary:")])]
    return {"integrated_lufs": integrated,
            "max_short_term_lufs": max(short) if short else None,
            "true_peak_dbtp": float(peak.group(1)) if peak else None}


def render(data: dict, root: Path, out: Path, ffmpeg: str = "ffmpeg", work: Path | None = None,
           loudness: float | None = None, font: str | None = None) -> dict:
    report = cutlist.validate(data)
    if not report.errors:
        cutlist.validate_probe(data, root, report, ffprobe_beside(ffmpeg))
    if report.errors:
        raise RenderError("cut list errors:\n  " + "\n  ".join(report.errors))
    temporary = None
    if work is None:
        temporary = tempfile.TemporaryDirectory()
        work = Path(temporary.name)
    work.mkdir(parents=True, exist_ok=True)
    try:
        renderer = Renderer(data, root, work, ffmpeg, font)
        names = [renderer.segment(i).name for i in range(len(data["events"]))]
        script = work / "picture.ffconcat"
        script.write_text(make_concat.segments_script(data, names), encoding="utf-8", newline="\n")
        mix = renderer.mix_audio()
        gain, limited = 0.0, False
        measured = measure_loudness(ffmpeg, mix) if data.get("audio") else None
        if loudness is not None and measured:
            # One static gain: dynamic normalisation would lift the stop-downs back up.
            gain = loudness - measured["integrated_lufs"]
            ceiling = -1.5 - measured["true_peak_dbtp"]   # leave room for lossy encoding
            gain, limited = min(gain, ceiling), ceiling < gain
        out.parent.mkdir(parents=True, exist_ok=True)
        run([ffmpeg, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(script.resolve()),
             "-i", str(mix.resolve()), "-map", "0:v", "-map", "1:a", "-af", f"volume={gain:.2f}dB",
             "-vf", "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709",
             "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
             "-r", renderer.rate, "-c:a", "aac", "-b:a", "192k", "-ar", str(SAMPLE_RATE),
             "-movflags", "+faststart", str(out.resolve())])
    finally:
        if temporary:
            temporary.cleanup()
    result = {"output": out.name, "frames": cutlist.total_frames(data), "gain_db": round(gain, 2)}
    if loudness is not None:
        result["gain_limited_by_true_peak"] = limited
    if data.get("audio"):
        result["loudness"] = measure_loudness(ffmpeg, out)
    return result


def decode_frames(ffmpeg: str, path: Path, size):
    """Yield RGB arrays for every decoded frame."""
    import numpy as np
    width, height = size
    process = subprocess.Popen(
        [ffmpeg, "-v", "error", "-i", str(path), "-map", "0:v:0", "-fps_mode", "passthrough",
         "-vf", "scale=in_color_matrix=bt709:in_range=tv", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE)
    length = width * height * 3
    while True:
        chunk = process.stdout.read(length)
        if len(chunk) < length:
            break
        yield np.frombuffer(chunk, np.uint8).reshape(height, width, 3)
    process.stdout.close()
    process.wait()


def verify_codes(data: dict, path: Path, ffmpeg: str = "ffmpeg") -> list[str]:
    """Compare every frame of the render with the cut list, using make_test_media.py codes."""
    import make_test_media
    expected: list = []
    for index, event in enumerate(data["events"]):
        mix = cutlist.transition_frames(event)
        for i in range(event["duration"]):
            if i < mix or event["type"] == "title":
                expected.append("skip")
            elif event["type"] == "black":
                expected.append("black")
            else:
                number = data["media"][event["media"]].get("code")
                expected.append("skip" if number is None else (number, event["src_in"] + i))
    problems, count = [], 0
    for count, image in enumerate(decode_frames(ffmpeg, path, data.get("resolution", [1920, 1080])), 1):
        if count > len(expected):
            continue
        want = expected[count - 1]
        if want == "black":
            if image.mean() > 8:
                problems.append(f"frame {count - 1}: expected black")
        elif want != "skip":
            got = make_test_media.read_code(image)
            if got != want:
                problems.append(f"frame {count - 1}: expected clip {want[0]} frame {want[1]}, got {got}")
    if count != len(expected):
        problems.append(f"render has {count} frames; the cut list has {len(expected)}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render a trailer cut list with FFmpeg.")
    parser.add_argument("cutlist", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--media-root", type=Path, help="folder media paths are relative to")
    parser.add_argument("--work", type=Path, help="keep segments, mix.wav and picture.ffconcat here")
    parser.add_argument("--loudness", type=float, help="static gain towards this integrated LUFS, e.g. -23")
    parser.add_argument("--font", help="TrueType or OpenType file for title cards")
    parser.add_argument("--verify-codes", action="store_true",
                        help="check every frame against the codes in make_test_media.py clips")
    parser.add_argument("--ffmpeg", default=os.environ.get("FFMPEG", "ffmpeg"))
    args = parser.parse_args(argv)
    if not shutil.which(args.ffmpeg):
        print(f"error: {args.ffmpeg} not found; put FFmpeg on PATH or set FFMPEG", file=sys.stderr)
        return 2
    try:
        data = cutlist.load(args.cutlist)
        result = render(data, args.media_root or args.cutlist.parent, args.out, args.ffmpeg,
                        args.work, args.loudness, args.font)
        if args.verify_codes:
            problems = verify_codes(data, args.out, args.ffmpeg)
            result["verified_frames"] = result["frames"] - len(problems)
            result["problems"] = problems[:20]
    except (cutlist.CutListError, RenderError, ValueError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 1 if result.get("problems") else 0


if __name__ == "__main__":
    sys.exit(main())
