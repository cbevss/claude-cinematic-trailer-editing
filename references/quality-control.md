# Quality control

Sign off each block. Thresholds marked "house rule" may be broken on purpose; write down why.

## Structure

- [ ] The promise sentence from the brief is what a first-time viewer says back.
- [ ] Something happens in the first 2 seconds (house rule); no unbranded logo wait at the head of a feed version.
- [ ] Each section is distinguishable with the picture off (sound changes) and with the sound off (cut length or image changes).
- [ ] `tension.py`: peak in the second half; climax the highest picture section; every stop-down below the section before it, or the finding is explained.
- [ ] No shot used twice within 10 seconds unless as a deliberate callback.
- [ ] Nothing in the cut reveals what the brief says must stay hidden.

## Picture

- [ ] `cutlist.py validate` returns 0 errors; every warning read.
- [ ] Runtime equals the target to the frame (`target_frames`).
- [ ] Cuts marked `beat` change picture on the beat frame or one before.
- [ ] No shot under 6 frames outside a micro-montage (house rule).
- [ ] No more than 3 flashes in any second; a photosensitivity test passed if the delivery requires one (broadcasters in some territories do).
- [ ] Every card: spelling, exact legal text, hold at least characters ÷ 15 s, inside title safe.
- [ ] No single black or flash frames left by gaps: step through each section edge.
- [ ] Ends on black or a held card for at least 12 frames.

## Sound

- [ ] Stop-downs contain only what was intended.
- [ ] No click at any music edit (listen on headphones).
- [ ] Dialogue intelligible over music on a phone speaker.
- [ ] Loudness and true peak meet the delivery specification; for EBU short form: -23 LUFS, short-term at most -18 LUFS, true peak at most -1 dBTP.
- [ ] Music and effects licences cover trailer and advertising use.

## Files

- [ ] Frame rate, raster and codec match the specification; frame count equals the cut list.
- [ ] Sound and picture start together: check the first hit against its frame.
- [ ] EDL event count, record start and drop-frame flag correct; conform compared with the reference.
- [ ] Muted version understandable, if it will autoplay muted.
- [ ] Captions supplied where required.

## Machine checks

```bash
python scripts/cutlist.py validate cutlist.json --media-root media --probe --strict
python scripts/render_assembly.py cutlist.json --media-root media --out review.mp4 --work work
python scripts/tension.py cutlist.json --sheet sheet.json --audio work/mix.wav --plot tension.png
python scripts/contact_sheet.py cutlist.json review.mp4 --out sheet.jpg
```
