# Basic: a 12 second teaser

A hand-written cut list: black, a fade up, shots that halve from two seconds to half a second, a one second stop-down, a title card on the hit, a button and black. 24 fps, 120 bpm, 288 frames.

## Run

From the skill root, with FFmpeg on PATH and NumPy and Pillow installed:

```bash
python scripts/make_test_media.py --spec examples/basic/media-spec.json --out out/basic/media
python scripts/cutlist.py validate examples/basic/cutlist.json --media-root out/basic/media --probe
python scripts/cutlist.py show examples/basic/cutlist.json
python scripts/make_edl.py examples/basic/cutlist.json --out out/basic/teaser.edl
python scripts/render_assembly.py examples/basic/cutlist.json --media-root out/basic/media --out out/basic/teaser.mp4 --loudness -23 --verify-codes
```

## Expected

- Validator: `0 error(s), 0 warning(s)`.
- `teaser.edl` equal to the committed `teaser.edl`.
- Render: 288 frames, `"problems": []`. In the run recorded here the mix came out at -24.7 LUFS integrated, -20.2 LUFS maximum short-term and -1.7 dBTP: the static gain stops at the true-peak limit before it reaches -23.

The footage is coloured shapes with a frame code along the bottom; the cue is synthesised.

## Status

Tested: Python 3.13, FFmpeg 9.1, NumPy 2.5.5, Pillow 13.0.0, Windows 11.
