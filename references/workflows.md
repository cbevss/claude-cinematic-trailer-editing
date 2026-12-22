# Production workflows

## A. From rushes to first assembly

1. **Brief.** Fill in `templates/trailer-brief.md`. Stop if the promise sentence or the runtime is missing.
2. **Log selects.** For every usable moment note source file, in and out frame, and one role: cold-open, build, climax, button, stopdown. Note the frame of any impact and the text of any line. Log far more than you need: five to ten times the finished shot count (house rule).
3. **Conform.** All sources to the timeline rate before logging, so frame numbers do not move. `ffmpeg -i in.mov -vf fps=24000/1001 ...` duplicates or drops frames; for 24 to 23.976 retime instead of dropping (see ffmpeg-production).
4. **Choose and lock the music edit.** A trailer is cut to an edited cue, not to a library track as delivered. Get tempo, beat times and section changes (audio-beat-analysis writes the `beat-timeline/1` JSON these scripts read). Mark rises, natural stops and big hits. Cutting the cue itself belongs to commercial-music-editing.
5. **Beat sheet.** `python scripts/beatsheet.py --preset teaser-30 --fps 24 --timeline cue.timeline.json --out sheet.json --markdown`. Read the notes it prints. Move section edges by hand where the music disagrees.
6. **Spine first.** Before any montage, place the lines or cards that carry the story, in order. Watch it with no other picture. If the story is not there, no cutting will add it.
7. **Draft.** `python scripts/draft_cutlist.py sheet.json selects.json --out cutlist.json`, or write the cut list by hand. The draft fills sections with accelerating shots on half beats; it does not know which picture is good.
8. **Validate and render.** `cutlist.py validate`, then `render_assembly.py ... --work out/work`.
9. **Review** in this order: once without stopping; once muted; once eyes closed; then frame by frame at each section edge.

## B. Cutting the sections

### Cold open
1. Pick the one moment that raises a question in under 3 seconds.
2. Cut in as late as the moment can be understood, out before it resolves.
3. Exit on a hit, a smash to black, or the first note of the cue.

### Escalation
1. Order shots by rising interest, then break the ramp with accents: after each line, one or two quick related shots.
2. Halve the shot length in steps (for example 2 bars, 1 bar, 2 beats, 1 beat) so the acceleration is heard.
3. Keep screen direction and eye position consistent across fast cuts, or the viewer spends the shot finding the subject.

### Stop-down
1. Find the natural stop or make one on a downbeat; fade the cut edge over 1 frame to 2 ms, never hard on a waveform peak.
2. Add the sweetener (hit or tail) on A2.
3. Put one thing in the gap; a line goes on A3. Set `"stopdown": true` so the validator fails if music leaks into it.
4. Re-enter on a downbeat with picture and sound together.

### Climax and micro-montage
1. Save the two best shots: one opens the climax, one closes it.
2. Build the burst from shots that read as a single shape.
3. End on something still for at least a second, or go straight to the title on the biggest hit.

### Title and button
1. Card on a downbeat, held for reading time plus any dissolve.
2. Silence or tail under the title; then the button; then black with at least 12 frames before the file ends.

## C. Teaser for a product (30 s)

| Time | Picture | Sound |
|---|---|---|
| 0 to 5 s | The problem as one image, unexplained | Ambience, one designed sound |
| 5 to 15 s | Detail shots of the product that hide its whole shape | Cue enters and climbs |
| 15 to 16.5 s | Black, or a finger about to touch | Stop-down |
| 16.5 to 25 s | The product revealed, in use, fast | Cue at full |
| 25 to 28 s | Name and date card | Tail |
| 28 to 30 s | One playful last detail, then black | A single sound |

Product-commercial structures that are not trailer-shaped (problem to solution, feature demo) belong to premium-product-commercials.

## D. Cutdowns

Do not shorten by trimming every shot. Rebuild from the structure:

| From 60 s to | Keep | Drop |
|---|---|---|
| 30 s | cold open, a compressed build, one stop-down, climax, title | introduction, turn |
| 15 s | one hook, four to eight climax shots, title | stop-down unless it is the idea |
| 6 s | one image, one hit, title | everything else |

Run `beatsheet.py` again with the shorter preset and a cut-down of the cue.

## E. Turning the cut into a finishing handoff

1. `make_edl.py cutlist.json --out trailer.edl` for the conform. Send the sources, the reel table and a reference render with it.
2. Rebuild in the finishing system what an EDL cannot hold: titles, gain, fades, resizes (`interchange.md`).
3. Compare the conformed picture with the reference render at every cut.

## Decision points

| Situation | Do |
|---|---|
| No music yet | Cut a paper edit to a click at the intended tempo; expect to move every cut |
| Music changes after picture lock | Re-run analysis; re-derive cut frames from the new times; do not nudge by ear |
| Not enough strong shots | Shorten the trailer. Do not repeat shots within 10 s |
| Client wants every feature | Keep the structure; put the list on the landing page |
| Dialogue will not fit the gap | Lengthen the stop-down by whole beats or bars, never by fractions |
