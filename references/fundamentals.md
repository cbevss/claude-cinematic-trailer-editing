# Trailer editing fundamentals

The model this skill works from: what a trailer is made of, how time is counted, and the numbers that decide a cut. Craft claims are tied to the sources in `sources.md`; values marked "house rule" are this skill's working defaults, chosen to be checkable, not industry statistics.

## Contents

1. What a trailer does
2. Structure
3. Runtime
4. Rise, release and accents
5. Stop-downs and silence
6. Micro-montage
7. Title cards
8. The button
9. Time, tempo and frames
10. Cutting on and against the beat
11. Sound and loudness

## 1. What a trailer does

A trailer sells a feeling and a question. It is not a summary. A teaser sells the existence and the tone of something with very little detail; a full trailer lays out a premise, raises stakes and withholds the answer. An advert cut in trailer style borrows the grammar (cold open, rise, silence, hit, card) for a product.

Decide the one sentence the viewer should be able to say afterwards. Every shot either sets it up, escalates it or pays it off. A great shot that does none of these is out.

## 2. Structure

The common shape has three acts (premise, escalation, then a signature piece of music over a montage that ends on the title), usually framed by a cold open before and a button after. Trailer editor Derek Lieu's version has six steps: cold open, introduction, escalation, twist, climax, button.

| Section | Job | Material | Failure when it is wrong |
|---|---|---|---|
| Cold open | Stop the viewer leaving | One self-contained moment: an image, a line, a small joke or shock | Logos and slow establishing shots lose a feed viewer |
| Introduction | Who, where, what is normal | Longer shots, sync dialogue, ambience | Too fast to understand, so nothing later has stakes |
| Escalation | Something goes wrong and gets worse | Shorter shots, a rising cue, accents | A flat list of events with no cause |
| Stop-down | Breathe, and make one thing land | One line, one image or black | Silence with nothing in it, or three in a row |
| Turn (longer formats) | The new question | A new cue or a new layer | Repeats escalation at the same level |
| Climax | Maximum density | Fastest cuts, signature hits, micro-montage | Peaks early, then sags |
| Title | Name it | Card, with date or call to action | Too short to read |
| Button | Leave them with one more | One beat of humour, threat or wonder | Explains the joke, or reveals the ending |

Cold open length varies widely: a teaser can do it in under 10 seconds, while some full trailers spend 40 seconds or more on a comic opening before the music starts. Length it by the moment, then cut everything that is not the moment.

## 3. Runtime

| Format | Typical length | Notes |
|---|---|---|
| Bumper or micro-teaser | 5 to 10 s | One image, one card |
| TV or web spot | 15, 30, 60 s | 30 and 60 are the usual TV spot lengths |
| Teaser | 15 to 90 s | No fixed rule |
| Theatrical trailer | up to 2 min 30 s | The long-standing MPA ceiling; exhibitors asked in 2014 for 2 min, and it was widely ignored |

Platforms and broadcasters set their own limits. Read the current delivery specification before cutting; do not rely on this table for compliance.

## 4. Rise, release and accents

A straight ramp from the dullest shot to the best loses people early. Draw the curve as a rising line with peaks and valleys: a short burst (an accent) after a line of dialogue, related to what was just said, then back down, each peak higher than the last. Without accents a trailer reads as one run-on sentence.

Levers that raise tension, in roughly the order they are cheap to change:

| Lever | Up | Down |
|---|---|---|
| Shot length | shorter | longer |
| Music | added layers, faster subdivision, riser, higher register | thinner, drone, silence |
| Sound design | hits on cuts, rising noise | room tone, a single sound |
| Picture | motion towards camera, closer framing, higher contrast | wide, still, dark |
| Words | fragments that pose a question | a whole sentence that answers it |

Change two or three together at a section boundary. Changing only shot length produces fast cutting that does not feel faster.

Cutting rate and average shot length are reciprocals, not the same description: an average hides where the cuts are. Plot cuts per second over time (`scripts/tension.py`) and quote the median shot length per section.

## 5. Stop-downs and silence

A stop-down halts the music so momentum stops. It is not the drop: the drop is the full-energy entry that often follows. Use it to emphasise a line, punch a joke, close a mini climax, or hand over to a new cue.

- Stop on a natural beat of the cue, normally a downbeat. A stop in the middle of a phrase sounds like a fault.
- A stop made by editing sounds clipped because nothing rings out. Sweeten it with a hit, a cymbal or a reverb tail that is not in the track.
- Give the gap one job: one line, one look, or black.
- Re-enter decisively on a downbeat with a hit. A weak return is worse than no stop.
- Count (house rule): one in a 15 or 30 s piece, one or two in 60 to 90 s, two to four in two minutes or more. Too many and the trailer keeps restarting and feels long.
- Length (house rule): 1 to 4 beats for a punch, 1 to 2 bars if a line has to be spoken.

Silence need not be digital zero. Room tone or a low drone under a line usually sounds better on speakers; digital silence reads as a dropout on some platforms. Decide, and check the mix measures what you decided.

## 6. Micro-montage

A burst of very short shots, too fast to read individually, that reads as "a great deal more happens".

| Parameter | Working value (house rule) |
|---|---|
| Shot length | 2 to 6 frames at 24 fps |
| Total length | 0.5 to 2 s |
| Composition | subject near the centre or where the last shot left the eye |
| Content | high contrast, one shape per shot; no text, no faces that need recognising |
| Exit | a held shot, black or the title, at least 1 s |

Lock it to a subdivision of the beat (quarter beats) or to the sound design hits. Black frames between shots turn it into flashing: keep to no more than three flashes in any one second (WCAG 2.3.1) unless a proper photosensitivity test passes, and remember that large high-contrast alternation between bright pictures also counts. The validator here only counts short black events; it does not measure luminance.

## 7. Title cards

- Few words: one idea per card, seven words or fewer (house rule).
- Hold: at least the longer of 5/6 s and characters ÷ 15 seconds (house rule, slower than the 20 characters per second ceiling for adult subtitles in Netflix's English guide, since a card is new information in new type).
- Count: 2 to 4 cards besides the title in 30 to 60 s, none if dialogue already tells the story.
- Cards state the promise, not the feature list.
- If the piece autoplays muted, the first card or the opening image has to make sense before the 5 second mark without sound.

| Card text | Characters | Hold at 24 fps |
|---|---|---|
| SOON | 4 | 20 frames (floor) |
| ONE LAST CHANCE | 15 | 24 |
| NORTHLIGHT COMING SOON | 22 | 36 |
| 38 characters | 38 | 61 |

## 8. The button

A short beat after the title: a last line, a reaction, an image that complicates. 1 to 4 s (house rule), then black. It works because the viewer has relaxed. It must not be needed to understand the trailer, because some viewers leave at the title.

## 9. Time, tempo and frames

- Count in frames. Seconds are only for placing a musical event.
- One beat = 60 ÷ bpm seconds = 60 × fps ÷ bpm frames. One 4/4 bar = 240 ÷ bpm seconds.

| bpm | frames per beat at 24 | at 23.976 | at 25 | at 29.97 |
|---|---|---|---|---|
| 90 | 16 | 15.98 | 16.67 | 19.98 |
| 96 | 15 | 14.99 | 15.63 | 18.73 |
| 100 | 14.4 | 14.39 | 15 | 17.98 |
| 120 | 12 | 11.99 | 12.5 | 14.99 |
| 140 | 10.29 | 10.28 | 10.71 | 12.84 |

- Compute each cut from its absolute time, `floor(beat_time × fps)`. Adding a rounded beat length repeatedly drifts: at 120 bpm and 23.976 fps, adding 12 each time is 3 frames late after 200 beats.
- 23.976 is 24000/1001 and 29.97 is 30000/1001. Store the fraction.
- Non-drop timecode at these rates counts 24 or 30 labels per second and runs slow against the clock: 86,400 frames at 23.976 fps is labelled 01:00:00:00 and lasts 3603.6 s.
- Drop-frame (29.97 and 59.94 only) skips labels, never frames: ;00 and ;01 (;00 to ;03 at 59.94) at the start of each minute except every tenth.

`scripts/timecode.py` does all of these.

## 10. Cutting on and against the beat

On the beat:

- The picture should change on the frame containing the beat, or one before. Viewers notice sound arriving early far sooner than sound arriving late: the broadcast lip-sync recommendation ITU-R BT.1359 puts detectability at about 45 ms with sound ahead and 125 ms with sound behind. A cut that is late puts the sound ahead. That recommendation measured lip sync, not edits, so treat it as a reason for the direction of the error, not as a tolerance for cuts.
- `floor(beat_time × fps)` gives exactly this.
- For an impact inside the shot (a door, a landing, a tap), put the impact on the beat, not the cut: `src_in = impact_source_frame - (beat_frame - record_in)`.

Against the beat, on purpose:

- Dialogue: cut on the end of the thought, then let the next downbeat carry the reaction.
- Action: cut inside the movement and let the movement, not the edit, resolve on the beat.
- Syncopation: cut on the off beat for two or four shots, then land the next one square. The landing feels larger.
- Relief: hold through a downbeat the viewer expects you to cut on.

If every cut is on the beat for more than about two bars at one length, the edit becomes a slideshow. Vary the length, not the accuracy: a cut meant to be on the beat should be exact, and a cut meant to be free should be clearly free (three frames or more away).

## 11. Sound and loudness

Trailer cuts are usually carried by sound: a riser into a section, a hit on the card, the music pulled for a line. Much of it is built in the edit, not taken from the source pictures.

For web and broadcast adverts and promos, EBU R 128 s1 sets -23 LUFS programme loudness, a maximum short-term loudness of -18 LUFS and a maximum true peak of -1 dBTP. Normalise with one static gain; dynamic normalisation raises the stop-downs back up. Streaming platforms and cinema have their own rules, which are not covered or verified here, so take the figures from the delivery specification. Mixing and mastering belong to the audio-mastering and cinematic-sound-design skills.
