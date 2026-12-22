# Cut list, CMX 3600 EDL and FFmpeg concat

## Contents

1. The cut list
2. CMX 3600 as written here
3. What an EDL does not carry
4. The concat demuxer
5. The renderer

## 1. The cut list

Schema: `templates/cutlist.schema.json`. Essentials:

```json
{"schema": "trailer-cutlist/1", "fps": "24000/1001", "record_start": "01:00:00:00",
 "media": {"s1": {"path": "s1.mov", "reel": "A001", "start_tc": "10:00:00:00", "frames": 240}},
 "events": [
  {"type": "clip", "media": "s1", "src_in": 24, "duration": 36, "sync": "beat"},
  {"type": "black", "duration": 12, "stopdown": true},
  {"type": "title", "text": "SOON", "duration": 48}],
 "audio": []}
```

- `src_in` counts frames from the first frame of the file; `start_tc` is the file's starting timecode and is added only in the EDL. It is read with the list's drop-frame setting; mixing drop and non-drop sources in one 29.97 list is not supported.
- Events follow one another. There is no record position to get wrong.
- `transition_in: {"type": "dissolve", "frames": 12}` starts the dissolve at this event's record in. The outgoing source continues for 12 frames past its own out point, so it needs that handle.
- Audio events are placed by `record_in` on A1 (music), A2 (effects) or A3 (lines). Events on one track may not overlap; a hit under a line is two tracks. A mono file plays at its own level on both sides.
- `grid` is `bpm` and `offset_seconds`. When the beats are not evenly spaced, `beatsheet.py` adds their measured times as `grid.beats`, and the draft and the validator follow those.

## 2. CMX 3600 as written here

```text
TITLE: HALFLIGHT TEASER DF
FCM: DROP FRAME

003  B001     V     C        00:00:03;01 00:00:03;01 01:00:57;11 01:00:57;11
003  B002     V     D    012 00:00:01;00 00:00:03;12 01:00:57;11 01:00:59;23
* FROM CLIP NAME: shot01.mp4
* TO CLIP NAME: shot02.mp4
```

| Field | Columns (1-based) | Content |
|---|---|---|
| Event number | 1 to 3 | 001 to 999 |
| Reel | 6 to 13 | up to 8 characters; `BL` is black; `AX` an auxiliary source such as a title |
| Channel | 15 to 19 | `V`, `A` (audio 1), `A2`, `A3` |
| Transition | 21 to 29 | `C`, or `D` followed by the length in frames |
| Source in, source out, record in, record out | from 30 | HH:MM:SS:FF; out points are exclusive |

Rules the writer follows:

- A cut is one line. A dissolve is two lines under one event number: a zero-length `C` line on the outgoing reel at its out point, then the `D` line on the incoming reel.
- `record out` of each picture event equals `record in` of the next.
- `FCM: DROP FRAME` or `FCM: NON-DROP FRAME` follows the title. Drop-frame labels are written with `;`; `--colon` writes `:` for systems that reject it.
- Comments start with `*`. `* FROM CLIP NAME:` carries the file name, which is how long names survive the 8-character reel.
- CRLF line endings, ASCII. Characters outside ASCII become `?`.
- At most 999 events; split longer work into reels.
- A fade up on frame 0 is legal in the two-line form, but OpenTimelineIO's reader rejects a list that starts with a transition. Put a few black frames first; the validator warns.

The field layout follows what the OpenTimelineIO CMX 3600 adapter writes and reads. The governing text (SMPTE 258M) is paywalled and was not consulted. The three example EDLs here are read back by that adapter with the expected track lengths; none has been imported into an editing system.

Audio 3 is written with the channel code `A3`, which OpenTimelineIO reads as a third track. Some lists carry audio 3 and 4 in a separate `AUD` line instead, so check that the receiving system shows the lines track; otherwise deliver it as a stem.

Speed changes (`M2` lines), wipes, keys, split edits and video-and-audio combined channels are not written.

## 3. What an EDL does not carry

| Not carried | Rebuild from |
|---|---|
| Title text and design | the cut list and the design files |
| Gain, fades, ducking | the mix, or deliver stems |
| Position, scale, speed | a reference render and notes |
| More than one video track | a second list, or use an XML or AAF export from the NLE |
| Source frame rate | state it in the handoff |

## 4. The concat demuxer

```text
ffconcat version 1.0
file 'shot.mov'
inpoint 0.041709
outpoint 1.021855
duration 1.001000
```

- The header must be exactly the first line. Quote paths; `'` inside a path is written `'\''`.
- `-safe 0` is needed for absolute paths, `..` and unusual characters.
- `inpoint` seeks to a keyframe at or before the time, and `outpoint` is compared with decode timestamps. FFmpeg documents that both work best with intra-only codecs.
- Measured here with FFmpeg 9.1 (`examples/advanced/concat_accuracy.py`): 24 ranges, 341 frames wanted. Intra-only source: 341 output frames, all correct. H.264 with a 48-frame GOP: 864 output frames and none in its right place.
- So `make_concat.py` refuses inpoint mode for sources with non-keyframes.
- ProRes 422 and DNxHR SQ in MOV: 20 random ranges each, all 232 frames correct (FFmpeg 9.1, 23.976 fps).
- This script rounds `inpoint` up to the next microsecond and puts `outpoint` half a frame early. That was exact at 23.976 over 80 random ranges on intra sources.
- The demuxer cannot dissolve or make titles.

## 5. The renderer

`render_assembly.py` avoids the problem above:

1. Each picture event is decoded and cut with `trim=start_frame=..:end_frame=..` (frame numbers, exact for any GOP, at the cost of decoding from the start of the file), scaled and padded to the timeline raster, and written as a lossless intra-only segment.
2. Dissolves use `xfade` between the outgoing handle and the incoming clip.
3. Segments are joined with the concat demuxer (`make_concat.py` segments mode).
4. Audio events are trimmed by sample, faded (2 ms on any cut edge), delayed by sample count and summed without automatic scaling (`amix=normalize=0`).
5. `--loudness` applies one static gain towards the target, limited so the true peak of the mix stays under -1.5 dBTP before AAC encoding. The printed `gain_limited_by_true_peak` says whether that limit was reached.
6. The file is tagged BT.709.

The result is a review file (H.264 CRF 18, AAC 192 kb/s), not a master. It does no colour management: feed it sources that are already BT.709 SDR. Masters belong to ffmpeg-production and cinematic-colour-grading.

For long sources, make trimmed intra-only selects first; decoding a long file once per event is slow.
