# Advanced: 29.97 drop-frame teaser and concat accuracy

## The teaser

`build_cutlist.py` writes a 647 frame cut at 30000/1001 and 100 bpm, where a beat is 17.98 frames. It uses:

- a beat of black, then two dissolves (the fade up is not on frame 0, so EDL readers accept it);
- shots stepping from 2 beats to 1;
- a stop-down that holds one picture while the music is gone;
- a two beat micro-montage with quarter-beat slots, two of them black;
- a riser placed by its end, so it finishes into the stop-down, and a hit on the title;
- drop-frame record timecode that starts at 01:00:55;00 and crosses the skipped labels at 01:01:00.

From the skill root, with FFmpeg on PATH and NumPy and Pillow installed:

```bash
python examples/advanced/build_cutlist.py --out-dir out/advanced
python scripts/make_test_media.py --spec out/advanced/media-spec.json --out out/advanced/media
python scripts/render_assembly.py out/advanced/cutlist.json --media-root out/advanced/media --out out/advanced/teaser.mp4 --work out/advanced/work --loudness -23 --verify-codes
python scripts/make_edl.py out/advanced/cutlist.json --out out/advanced/teaser-df.edl
python scripts/contact_sheet.py out/advanced/cutlist.json out/advanced/teaser.mp4 --out out/advanced/sheet.jpg --columns 7
```

Expected: 647 frames, `"problems": []`; `cutlist.json` and `teaser-df.edl` equal to the copies here. Recorded mix: -23.7 LUFS integrated, -20.7 LUFS short-term, -2.2 dBTP.

## Concat accuracy

```bash
python examples/advanced/concat_accuracy.py --work out/concat-accuracy
```

Cuts 24 ranges with `inpoint`/`outpoint` from an intra-only clip and from a 48-frame GOP clip, then reads every output frame. Recorded result:

| Source | Frames wanted | Frames output | Correct |
|---|---|---|---|
| H.264, every frame a keyframe | 341 | 341 | 341 |
| H.264, 48-frame GOP | 341 | 864 | 0 |

FFmpeg prints many `non monotonically increasing dts` messages while the second case is read back. They are the symptom being measured, not a fault in the script.

## Status

Tested: Python 3.13, FFmpeg 9.1, NumPy 2.5.5, Pillow 13.0.0.
