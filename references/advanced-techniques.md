# Advanced techniques

## Sound leads picture

Let the next section's sound start before its picture: a riser that ends exactly on the cut, a line that begins over the last frames of the outgoing shot, a hit that rings across a smash to black. In the cut list this is just an audio event whose `record_in` is earlier than the picture event. For a riser, place it by its end: `record_in = downbeat_frame - riser_frames`.

## Cut to the hit, not the grid

Designed hits rarely sit exactly on the beat grid. Analyse the final mix or the SFX for onsets (audio-beat-analysis) and put the card or smash on the onset frame. Set `"sync": "free"` on those events so the validator does not argue.

## Stop-down variants

| Variant | How | Use |
|---|---|---|
| Hard stop with tail | Cut the cue, add reverb or a recorded tail | Default |
| Suck-back | Reverse a hit or cymbal into the gap, then nothing | Before the biggest reveal |
| Held picture | Keep one shot running, lose the music | A performance or a detail that can carry it |
| Black with line | Black, one spoken line | When the line is the hook |
| False ending | Stop, show the title, then crash back in | Once, late, in comedy or action |

## Phrase-level acceleration

Shorten by musical unit: 8 beats, 4, 2, 1, half, quarter. Each step should last one bar or one phrase so the ear can register it. Jumping straight from 2 bars to quarter beats sounds like a mistake; shrinking by a frame or two per shot is not heard at all.

## Eye-trace across fast cuts

For shots under half a second, the viewer reads only what is already under their eye. Before fixing a climax, note the point of interest of each shot's first and last frame, and reframe (a punch-in of up to 10 per cent is usually clean from a higher-resolution source) so consecutive points are close. Matching shapes and positions across a cut in detail belongs to match-cut-transitions.

## Misdirection without lying

Trailers recombine: a line from one scene over a reaction from another. It is normal craft for tone, and it becomes a problem when it promises something the thing does not contain. For adverts, showing a product doing what it cannot do is likely to breach advertising rules. Keep a note of every constructed exchange and every speed change on product footage, and have the brand owner sign them off.

## Speed and retiming

A whip into a smash cut or a ramp that lands on the beat adds energy. The cut list here has no retime field: retime the clip first, render it as new media, and log that file. Curves and interpolation belong to speed-ramping.

## The assembly as data

Because the cut list is JSON with integer frames:

- Generate alternates: swap the cold open, keep everything else, render both, compare.
- Diff versions: one event per line makes `git diff` readable.
- Check rules automatically in a build step: `cutlist.py validate --strict` and `render_assembly.py --verify-codes` (with coded test media) or a frame count.
- Keep the beat sheet and the music timeline beside it, so a re-edited cue can be reapplied.

## Measuring what the edit does

`tension.py` blends cutting rate (60 per cent) and level (40 per cent) into one curve. It catches a climax that comes early, a stop-down that is not quiet and a long flat middle. A line spoken in a stop-down is reported as sound on A3; that is a prompt to check, not a fault. It cannot see acting, camera movement, meaning or music harmony. A low reading under a strong performance is correct to ignore; record why.
