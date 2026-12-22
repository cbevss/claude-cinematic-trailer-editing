---
name: cinematic-trailer-editing
description: "Cuts trailers and teasers: beat sheets, cold open, rise and release, stop-downs, micro-montage, title cards, button, cut lists to CMX3600 EDL and FFmpeg assembly. Use for a trailer or trailer-style advert that is flat, a feature list or peaks early, or to turn a cut list into a render. Not for product commercial structure (premium-product-commercials), music cutdowns (commercial-music-editing) or short-form retention (social-media-retention)."
license: MIT
compatibility: "Scripts need Python 3.13; FFmpeg and ffprobe for rendering (tested with 9.1 only); NumPy for test media; Pillow for title cards and contact sheets; matplotlib for plots."
metadata:
  author: cbevss
  version: "1.0.0"
  collection: cinematic-production-skills
  category: editing
---

# Cinematic trailer editing

Plan, cut and assemble a trailer or teaser-style advert: a beat sheet locked to the music, a frame-accurate cut list, a render to review and an EDL to finish from. The core principle: **a trailer is one rising line with deliberate breaks in it.** Structure is decided before shots, every cut is a whole frame computed from the music, and each section changes more than one thing (length of shot, sound, picture).

## Settle first

Inspect before asking: footage (rates, rasters, durations), any music and its tempo, existing cut lists, the platform. Then ask only what changes the cut:

1. What should the viewer be able to say afterwards, in one sentence?
2. Runtime and where it plays (muted autoplay? cinema? broadcast?).
3. Is the music chosen and its edit locked?
4. What must be shown, and what must not be revealed?
5. Delivery frame rate exactly, and drop-frame or not at 29.97 and 59.94.

`templates/trailer-brief.md` records the answers. With no answers, assume a 30 s teaser at 24 fps and say so.

## Choose the approach

| Need | Use | Avoid |
|---|---|---|
| 15 or 30 s teaser | One hook, one build, one stop-down, climax, title | Explaining the premise |
| 60 to 90 s | Cold open, introduction, escalation, stop-down, climax, title, button | A single ramp with no breaks |
| 2 min or more | Two or three movements with their own stop-downs | One cue at one level |
| Music exists | Snap the beat sheet to its sections and downbeats | Cutting first and sliding the music after |
| No music | Cut a paper edit to a click; expect to redo cut points | Locking picture |
| A story or line carries it | Lay the lines first, montage around them | Cards that repeat the dialogue |
| Feature-led product | Trailer grammar around one promise | A card per feature |
| Review on this machine | `render_assembly.py` | `-f concat` with `inpoint` on camera files |
| Finishing in an NLE | EDL plus reference render | Expecting titles or gain in the EDL |

## Workflow

1. **Brief.** Exit check: promise sentence, runtime, frame rate and platform written down.
2. **Log selects** with a role each (cold-open, build, climax, button, stopdown), in and out frames, impact frames and line text. Exit check: every role in the plan has more material than it needs.
3. **Lock the music edit** and get its beat times. Exit check: tempo and bar 1 confirmed by ear or by the composer. A played or live cue needs its beat list (`--timeline`), not one tempo: a 1.5 per cent slowdown puts constant-tempo cuts several frames off.
4. **Beat sheet** (`beatsheet.py`). Exit check: sections sum to the runtime; printed notes resolved; the climax starts after the halfway point.
5. **Spine.** Place the lines or cards that tell it, in order. Exit check: the story is followable with everything else black.
6. **Cut** (`draft_cutlist.py`, or write the list). The draft writes only the title card and no lines: turn a clip event into a `title` event of the same duration for each other card, put lines on A3, then replace the draft's shot choices by eye. Exit check: `cutlist.py validate --timeline cue.timeline.json` reports 0 errors.
7. **Stop-downs and accents.** Exit check: each stop-down has `"stopdown": true`, nothing on A1 and one thing in it.
8. **Render and review** muted, then eyes closed, then section edges frame by frame. Exit check: `tension.py` findings fixed or explained.
9. **Hand off.** EDL, reference render, card text, music and SFX list. Exit check: EDL record start, FCM and event count checked.

## Rules and reasons

- **Picture changes on the beat frame or one before, never after** (`floor(time × fps)`). Sound arriving ahead of picture is noticed sooner than sound behind.
- **Compute every cut from absolute time.** Adding a rounded beat drifts.
- **Put the action's impact on the beat, not just the cut:** `src_in = impact_frame - (beat_frame - record_in)`.
- **Accelerate by musical units** (bar, 2 beats, 1, half, quarter), each held long enough to be heard.
- **Break the ramp.** Small accents after lines, a stop-down before the climax. Without valleys the peaks do not read.
- **A stop-down stops on a natural beat, gets a sweetener and carries one thing.** Too many make the piece restart over and over.
- **Cards: one idea, held at least characters ÷ 15 s** (never under 5/6 s).
- **The button adds; it never explains.** Some viewers leave at the title.
- **Micro-montage shots read as one shape each,** 2 to 6 frames; no more than three flashes a second.
- **One static gain for loudness.** Dynamic normalisation fills the silences.
- **`inpoint` on long-GOP files is wrong,** not slightly: tested, none of 341 frames landed correctly.

## Failure, cause, fix

| Failure | Cause | Fix |
|---|---|---|
| Feels like a slideshow | One shot length, every cut on the beat | Step lengths by section; add off-beat pairs and holds |
| Feels like a feature list | No promise, cards per feature | Cut to one sentence; drop what does not serve it |
| Peaks early then sags | Best shots and full cue spent in the first half | Reserve two shots and the biggest hit for the climax |
| Long and repetitive | Three or more stop-downs in a short piece; reused shots | Keep one; shorten rather than repeat |
| Stop-down sounds like a fault | Mid-phrase cut, dry | Move to a downbeat; add hit or tail |
| Fast but not exciting | Only the cut rate rose | Raise sound, motion and framing together |
| Card missed | Held too briefly, or over busy picture | Reading-time floor; card on black |
| Cuts feel late | Rounded up or drifting frames | Recompute with floor from exact rate |

## Acceptance criteria

- `cutlist.py validate`: 0 errors, warnings read and accepted in writing.
- Runtime equals `target_frames` exactly; all sources at the timeline rate.
- Beat cuts within -1 to 0 frames of the beat.
- Every stop-down has no music and measures quiet, apart from its one line or effect; title and cards meet reading time.
- `tension.py`: peak in the second half, climax the highest section.
- Render frame count equals the cut list; loudness and true peak meet the delivery specification.
- Ends on black or a held card.

`references/quality-control.md` has the full sign-off list.

## Scripts

```bash
S="${CLAUDE_SKILL_DIR}/scripts"
python "$S/beatsheet.py" --preset teaser-30 --fps 24 --timeline cue.timeline.json --out sheet.json --markdown
python "$S/draft_cutlist.py" sheet.json selects.json --out cutlist.json
python "$S/cutlist.py" validate cutlist.json --timeline cue.timeline.json --media-root media --probe
python "$S/cutlist.py" show cutlist.json
python "$S/render_assembly.py" cutlist.json --media-root media --out out/review.mp4 --work out/work --loudness -23
python "$S/tension.py" cutlist.json --sheet sheet.json --audio out/work/mix.wav --plot out/tension.png
python "$S/contact_sheet.py" cutlist.json out/review.mp4 --out out/sheet.jpg
python "$S/make_edl.py" cutlist.json --out trailer.edl
python "$S/make_concat.py" cutlist.json --media-root media --out out/cut.ffconcat
python "$S/timecode.py" tc 1800 --fps 29.97 --drop
python "$S/make_test_media.py" --out out/media
```

- `beatsheet.py`: preset structures (`--list`) snapped to music sections, downbeats and beats.
- `draft_cutlist.py`: fills sections from role-tagged selects. A draft, not an edit.
- `cutlist.py`: errors for structure, handles, audio and (with `--probe`) wrong or variable frame rate; warnings for craft rules.
- `render_assembly.py`: frame-exact review MP4; `--verify-codes` with the test media.
- `make_edl.py`: CMX 3600, cuts and dissolves, drop-frame.
- `make_concat.py`: ffconcat; refuses inpoint mode on long-GOP sources.
- `tension.py`, `contact_sheet.py`, `timecode.py`, `make_test_media.py`: measure, review, convert, test.

If `cue.timeline.json` does not exist, pass `--bpm` and `--first-beat` to `beatsheet.py` and drop `--timeline` from `validate`. Audio tracks: A1 music, A2 effects, A3 lines; events on one track may not overlap.

## Read when

| File | Read it when |
|---|---|
| `references/fundamentals.md` | Planning structure, pacing, stop-downs, cards, tempo arithmetic |
| `references/workflows.md` | Running a job end to end, product teasers, cutdowns |
| `references/advanced-techniques.md` | Split sound and picture, stop-down variants, eye-trace, alternates |
| `references/interchange.md` | Writing or debugging cut lists, EDLs, concat scripts, the renderer |
| `references/quality-control.md` | Before sign-off or delivery |
| `references/troubleshooting.md` | Something drifts, clicks, fails to import or looks wrong |
| `references/compatibility.md` | Another OS, FFmpeg, rate or NLE |
| `references/sources.md` | A claim needs checking |
| `examples/basic/README.md` | First run: 12 s teaser, validate, EDL, render |
| `examples/intermediate/README.md` | 30 s from music and selects, with tension plot |
| `examples/advanced/README.md` | 29.97 drop-frame, dissolves, micro-montage, concat accuracy |
| `templates/cutlist.schema.json` | Writing a cut list by hand |
| `templates/selects.example.json` | Logging selects for the draft builder |
| `templates/beatsheet-presets.json` | Adding or changing a structure |
| `templates/trailer-brief.md` | Starting a job |

## Related skills

- premium-product-commercials: product and software commercial structures and hero shots.
- commercial-music-editing: cutting the cue, button endings, cutdowns of music, ducking.
- audio-beat-analysis: tempo, beats, downbeats and onsets from the track.
- match-cut-transitions: aligning shape and motion across a cut.
- cinematic-sound-design: risers, impacts, whooshes and the effects stem.
- social-media-retention: short-form pacing and retention curves.
- ffmpeg-production: conforming, delivery encodes.

If a neighbour is not installed, say which part is outside this skill and carry on with the basics: a tap-tempo grid for beats, a fade and a hit for music and sound.
