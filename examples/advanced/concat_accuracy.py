#!/usr/bin/env python3
"""Measure what the concat demuxer's inpoint/outpoint does with intra and long-GOP sources.

Cuts the same list of 24 random ranges from an intra-only clip and from a clip with
a 48-frame GOP, then reads the frame code of every output frame.

    python examples/advanced/concat_accuracy.py --work out/concat-accuracy

Needs NumPy and FFmpeg on PATH.
"""
from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import make_concat  # noqa: E402
import make_test_media  # noqa: E402
import render_assembly  # noqa: E402

FPS = "24000/1001"
SIZE = [320, 180]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure concat inpoint accuracy by codec structure.")
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args(argv)
    args.work.mkdir(parents=True, exist_ok=True)
    rng = random.Random(5)
    ranges = [(rng.randrange(0, 150), rng.randrange(4, 30)) for _ in range(24)]
    results = {}
    for codec in ("intra", "h264"):
        clip = args.work / f"{codec}.mp4"
        make_test_media.write_clip(args.ffmpeg, clip, 1, 200, FPS, SIZE, codec)
        data = {"fps": FPS, "resolution": SIZE, "media": {"c": {"path": clip.name, "code": 1}},
                "events": [{"type": "clip", "media": "c", "src_in": a, "duration": n} for a, n in ranges]}
        script = args.work / f"{codec}.ffconcat"
        script.write_text(make_concat.inpoint_script(data, args.work, args.work), encoding="utf-8")
        out = args.work / f"{codec}-joined.mp4"
        subprocess.run([args.ffmpeg, "-v", "quiet", "-y", "-f", "concat", "-safe", "0", "-i", str(script),
                        "-c:v", "libx264", "-crf", "18", "-fps_mode", "passthrough", str(out)], check=True)
        wanted = [a + i for a, n in ranges for i in range(n)]
        got = [make_test_media.read_code(image)
               for image in render_assembly.decode_frames(args.ffmpeg, out, SIZE)]
        right = sum(1 for want, code in zip(wanted, got) if code == (1, want))
        results[codec] = {"wanted_frames": len(wanted), "output_frames": len(got), "frames_correct": right}
    print(json.dumps(results, indent=2))
    exact = results["intra"]["frames_correct"] == results["intra"]["wanted_frames"] == results["intra"]["output_frames"]
    return 0 if exact else 1


if __name__ == "__main__":
    sys.exit(main())
