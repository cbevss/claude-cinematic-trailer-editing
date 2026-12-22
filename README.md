<p align="center">
  <img src="assets/banner.svg" alt="Cinematic Trailer Editing: Build tension, land the hit, cut to black" width="100%">
</p>

# Cinematic Trailer Editing

> With this skill installed, Claude can plan a trailer against its music, write a frame-accurate cut list, render it to review and hand it on as a CMX 3600 EDL.

[![Validate](https://github.com/cbevss/claude-cinematic-trailer-editing/actions/workflows/validate.yml/badge.svg)](https://github.com/cbevss/claude-cinematic-trailer-editing/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/cbevss/claude-cinematic-trailer-editing?sort=semver)](https://github.com/cbevss/claude-cinematic-trailer-editing/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-compatible-informational)](https://agentskills.io)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-skill-8A63D2)](https://code.claude.com/docs/en/skills)

A trailer is one rising line with deliberate breaks in it. This skill gives Claude the structure (cold open, escalation, stop-down, climax, title, button), the numbers behind it (frames per beat, reading time, loudness limits) and scripts that turn a plan into something you can watch and conform.

It covers trailers, teasers and adverts cut in trailer style. The cut list is plain JSON with integer frames, so it can be checked, diffed and regenerated when the music changes.

![Contact sheet of a rendered 30 second teaser: a frame from each of the picture events, a timeline coloured by section and the audio waveform with a silent gap before the climax](assets/previews/assembly-30s.jpg)

The intermediate example, rendered by `scripts/render_assembly.py` with FFmpeg 9.1 and drawn by `scripts/contact_sheet.py`. The footage is synthetic shapes with a frame code along the bottom edge; the cue is synthesised by `scripts/make_test_media.py`. It shows the mechanics, not a finished advert.

## What it does

- Builds a beat sheet for 15, 30, 60, 90 or 150 seconds, with section edges snapped to the music.
- Drafts a cut list from role-tagged selects, accelerating shot length on the half beats of the music, including a tempo that moves.
- Validates the cut list: source ranges and dissolve handles, music inside stop-downs, late cuts, title reading time, flash count, and sources with the wrong or a variable frame rate.
- Writes CMX 3600 EDLs with dissolves and drop-frame timecode.
- Writes FFmpeg concat scripts, and refuses the case where they would cut in the wrong place.
- Renders a review MP4 that is exact to the frame and mixes the audio to the sample.
- Compares the finished cut's tension with the plan and draws it.

## Use cases

- A 30 second launch teaser cut to a licensed or commissioned cue.
- A game, film or event trailer that needs a shape before anyone opens an editor.
- A product advert that should build and hit, not list features.
- Alternate versions: swap the cold open or the card text and render again.
- Diagnosing an edit that feels flat, long or peaks too soon.
- Handing a cut to an editor or colourist as an EDL with a reference render.

## Install

Requires [Claude Code](https://code.claude.com/docs/en/setup). The commands use the [`skills` CLI](https://github.com/vercel-labs/skills), which needs Node.js 22.20 or newer.

Every project on this machine:

```bash
npx skills add cbevss/claude-cinematic-trailer-editing --agent claude-code --global --yes
```

One project (run in the project root):

```bash
npx skills add cbevss/claude-cinematic-trailer-editing --agent claude-code --yes
```

Without Node.js, clone the repository into your skills folder under the skill's name:

```bash
git clone https://github.com/cbevss/claude-cinematic-trailer-editing.git ~/.claude/skills/cinematic-trailer-editing
```

On Windows PowerShell use `git clone https://github.com/cbevss/claude-cinematic-trailer-editing.git "$HOME\.claude\skills\cinematic-trailer-editing"`. For a single project, clone into `.claude/skills/cinematic-trailer-editing` inside it.

Start a new Claude Code session, or run `/reload-skills`, then type `/cinematic-trailer-editing`.

To update: `npx skills update cinematic-trailer-editing --global`. To remove: `npx skills remove cinematic-trailer-editing --global --agent claude-code`.

To install the whole collection, see [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Use

Claude loads the skill when a request is about cutting a trailer or teaser. You can also call it with `/cinematic-trailer-editing` followed by the task.

```text
Plan a 30 second teaser for our note-taking app, fictional name Lowtide, to this 96 bpm cue.
Here are the selects in selects/ with notes. Draft a cut list and render it so I can watch it.
This trailer feels long and samey. Look at cutlist.json and tell me what to change, then change it.
Add a stop-down before the reveal and make sure no music leaks into it.
Make a 15 second cutdown of the 60 second trailer with the same ending.
Export a drop-frame EDL at 29.97 starting at 01:00:00;00 for the online.
Turn this paper edit into a cut list at 23.976 and check every cut against the beat.
```

## Example output

`scripts/beatsheet.py` on the intermediate example's synthesised cue (30 s, 24 fps):

| Section | In | Seconds | Frames | Shots | Shot length | Tension | Edge on |
|---|---|---|---|---|---|---|---|
| cold-open | 00:00:00:00 | 5.00 | 120 | 2 | 2.5 to 2 s | 0.6 to 0.45 | start |
| build | 00:00:05:00 | 10.00 | 240 | 7 | 2 to 1 s | 0.3 to 0.75 | section |
| stopdown | 00:00:15:00 | 1.25 | 30 | - | - | 0.05 to 0.05 | section |
| climax | 00:00:16:06 | 8.75 | 210 | 18 | 0.75 to 0.25 s | 0.85 to 1 | section |
| title | 00:00:25:00 | 2.50 | 60 | - | - | 0.55 to 0.45 | section |
| button | 00:00:27:12 | 1.88 | 45 | 1 | 2 to 2 s | 0.4 to 0.3 | downbeat |
| black | 00:00:29:09 | 0.62 | 15 | - | - | 0 to 0 | beat |

The tension of the cut drafted from that sheet, measured by `scripts/tension.py` (matplotlib 3.11.2). The dashed line is the plan.

![Plot of planned and measured tension over 30 seconds with cuts per second underneath](assets/previews/tension-curve.png)

The advanced example at 29.97 drop-frame, with dissolves, a held stop-down and a micro-montage, again rendered and drawn by this repository's scripts:

![Contact sheet of the 29.97 drop-frame example with timecodes crossing 01:01:00](assets/previews/assembly-df.jpg)

## Compatibility

| Item | Status |
|---|---|
| Python 3.13 on Windows 11 | Tested |
| FFmpeg 9.1: render, dissolve, mix, concat | Tested |
| 24, 23.976, 25, 29.97 drop-frame, 30 and 59.94 renders | Tested |
| EDL read back by OpenTimelineIO 0.18.1 | Tested |
| EDL import into Resolve, Premiere Pro or Avid | Conceptual |
| Linux and macOS with FFmpeg | Conceptual |
| Concat inpoint mode with ProRes 422 and DNxHR SQ | Tested |

The full matrix is in [references/compatibility.md](references/compatibility.md).

## Requirements

To use the guidance: Claude Code. Nothing else.

To run the scripts:

- Python 3.13 (tested). Planning, validation, EDL and concat scripts need only the standard library.
- FFmpeg and ffprobe (tested 9.1) for rendering, probing and contact sheets.
- NumPy for synthetic test media, Pillow for title cards and contact sheets, matplotlib for plots.

## Repository structure

```text
SKILL.md                    the working instructions
references/                 structure, workflows, techniques, interchange, QC, compatibility, sources
scripts/
  beatsheet.py              beat sheet from a preset and the music
  draft_cutlist.py          first cut list from selects
  cutlist.py                load, show and validate a cut list
  render_assembly.py        frame-exact review render
  make_edl.py               CMX 3600 EDL
  make_concat.py            FFmpeg concat script
  tension.py                planned against measured tension
  contact_sheet.py          one-image review of a render
  timecode.py               frames, seconds, drop-frame
  make_test_media.py        coded test clips and a synthetic cue
  validate.py               repository structure check
examples/                   basic, intermediate, advanced
templates/                  cut list schema, presets, selects example, brief
tests/                      pytest suite
assets/                     banner and previews
```

## Testing and validation

```bash
python -m pip install -r tests/requirements.txt pillow
python scripts/validate.py
python -m pytest tests -q
```

The tests cover timecode known answers (including every drop-frame number over an hour), validator rules, an EDL known answer, read-back of the example EDLs with OpenTimelineIO, concat script output, beat sheet and draft behaviour, the tension maths, and that the committed example outputs match what the scripts produce. With FFmpeg present they also render from long-GOP sources and check every frame, confirm the stop-down is silent, render at 25, 30 and 59.94 fps, check that a mono line keeps its level, and confirm that the verifier catches a one frame slip.

Local result on 2026-12-22 (Python 3.13, FFmpeg 9.1, Windows 11): 107 passed with FFmpeg on PATH; 97 passed and 10 skipped without it. CI runs the validator and the tests on Ubuntu without installing FFmpeg, so the render tests are expected to skip there.

Not tested: import of the EDLs into any editing system, real camera or screen-capture footage, recorded music, and rendering on Linux or macOS.

## Troubleshooting

- **Concat output is too long or shows the wrong frames.** The sources are long-GOP. Use `render_assembly.py`.
- **"conform it to ... first".** A source is at a different frame rate from the timeline.
- **"needs N more frame(s) of handle".** A dissolve runs past the end of the outgoing file.
- **Cuts drift late.** A rounded beat length is being added repeatedly, or 23.976 is being treated as 24.
- **The render is quieter than `--loudness` asked.** The gain stops at a -1.5 dBTP peak ceiling.

More in [references/troubleshooting.md](references/troubleshooting.md).

## FAQ

**Does it choose the best shots?** No. The draft places selects by the role you gave them, in order. Judging picture is the editor's job, and Claude's when it can look at the frames.

**Can I use my own structure?** Yes: add a preset to `templates/beatsheet-presets.json` or write the cut list directly.

**Why not XML or AAF?** An EDL is small, readable and widely accepted for a single picture track. For layered timelines, export XML or AAF from the editing system.

**Does it need music?** No. Give a tempo with `--bpm` and cut to a click, then expect to revise.

**Are the preset proportions industry statistics?** No. They are starting points written for this skill.

## Known limitations

- One picture track and three audio tracks; no retiming, wipes, keys or compositing.
- No colour management; review renders assume BT.709 SDR sources and are tagged as such.
- The EDL writer has been checked against one independent reader, not against editing systems.
- Tension measurement sees cuts and level only.
- The flash check counts short black events; it is not a photosensitivity test.
- The title renderer is a placeholder, not typography.

## Related skills

- [premium-product-commercials](https://github.com/cbevss/claude-premium-product-commercials) owns product and software commercial structures.
- [commercial-music-editing](https://github.com/cbevss/claude-commercial-music-editing) owns editing the music: cutdowns, splices, button endings, ducking.
- [audio-beat-analysis](https://github.com/cbevss/claude-audio-beat-analysis) owns tempo, beat and onset detection.
- [match-cut-transitions](https://github.com/cbevss/claude-match-cut-transitions) owns aligning two shots across a cut.
- [cinematic-sound-design](https://github.com/cbevss/claude-cinematic-sound-design) owns risers, impacts and the effects stem.
- [social-media-retention](https://github.com/cbevss/claude-social-media-retention) owns short-form pacing and retention curves.

The collection hub is [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Contributing

Corrections with sources and tested examples are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).

If this skill saves you time, a star helps other people find it.

## License

[MIT](LICENSE). No third-party media is bundled; all test footage and audio is generated by the code here.
