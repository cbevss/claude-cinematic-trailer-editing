# Intermediate: 30 seconds from music and selects

The working order of a real job: a locked cue with known beats and sections, a beat sheet snapped to it, role-tagged selects, a drafted cut list, a render and a tension check. 24 fps, 96 bpm (15 frames a beat).

## Run

From the skill root, with FFmpeg on PATH and NumPy, Pillow and matplotlib installed:

```bash
python scripts/make_test_media.py --spec examples/intermediate/media-spec.json --out out/intermediate/media
python scripts/beatsheet.py --preset teaser-30 --fps 24 --timeline out/intermediate/media/cue.timeline.json --out out/intermediate/beatsheet.json --markdown
python scripts/draft_cutlist.py out/intermediate/beatsheet.json examples/intermediate/selects.json --out out/intermediate/cutlist.json
python scripts/render_assembly.py out/intermediate/cutlist.json --media-root out/intermediate/media --out out/intermediate/teaser.mp4 --work out/intermediate/work --loudness -23 --verify-codes
python scripts/tension.py out/intermediate/cutlist.json --sheet out/intermediate/beatsheet.json --audio out/intermediate/work/mix.wav --plot out/intermediate/tension.png
python scripts/contact_sheet.py out/intermediate/cutlist.json out/intermediate/teaser.mp4 --out out/intermediate/sheet.jpg --columns 7
python scripts/make_edl.py out/intermediate/cutlist.json --out out/intermediate/teaser.edl
```

The `beatsheet.json`, `cutlist.json` and `teaser.edl` in this folder are the outputs of those commands.

## Expected

- Sections: cold open 0 s, build 5 s, stop-down 15 s, climax 16.25 s, title 25 s, button 27.5 s, black 29.375 s.
- 720 frames, every one matching the cut list.
- Peak of the measured curve at about 23 s. The stop-down reads above its planned value because the two second window reaches into the sections either side.
- Mix in the recorded run: -25.1 LUFS integrated, -19.6 LUFS short-term, -1.8 dBTP.

## What to change next

The draft takes selects in order. Reorder them, put an impact on the climax downbeat with `src_in`, and replace the last climax shots with a hold: the script cannot judge pictures.

## Status

Tested: Python 3.13, FFmpeg 9.1, NumPy 2.5.5, Pillow 13.0.0, matplotlib 3.11.2.
