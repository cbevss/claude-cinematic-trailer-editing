# Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Cuts drift later through the piece | A rounded beat length added repeatedly, or 24 assumed for 23.976 | Recompute each cut as `floor(time × fps)` with the exact fraction |
| Every cut feels late though frames look right | Picture one or more frames after the beat; or the player or AAC stream adds delay | Check against the mix WAV in the editor, not by eye in a media player |
| `-f concat` output is too long or shows wrong frames | `inpoint` on long-GOP sources | Use `render_assembly.py`, or transcode to intra (`-c:v libx264 -g 1`, ProRes, DNxHR) |
| `non monotonically increasing dts` from concat | Same cause | Same fix |
| `media X is 24 fps; conform it to 24000/1001 first` | Mixed rates | Retime or re-render the source, then re-log in and out frames |
| `media X has a variable frame rate` | Phone and screen recordings often are; frame numbers in them do not map to time | `ffmpeg -i in.mp4 -vf fps=30 ...` to a constant rate, then re-log in and out frames |
| Many `picture is N frames after the beat` warnings with `--timeline` | Cut list drafted from one `--bpm`, but the cue drifts | Draft again from a beat sheet built with `--timeline` |
| `overlaps audio N on A2` | A line and a hit on the same track | Lines on A3, effects on A2 |
| `dissolve needs N more frame(s) of handle` | Outgoing clip ends too near the end of its file | Move its `src_in` earlier or shorten the dissolve |
| `marked as a stop-down but music on A1 plays` | Music event not split around the gap | End it at the stop-down's record in; start the next at its record out |
| Click at a music edit | Cut mid-waveform | Fade 2 ms to 1 frame; better, edit at a zero crossing (commercial-music-editing) |
| Stop-down is not quiet in the delivered file | Dynamic loudness normalisation, or a tail on A2 | Use one static gain; check `tension.py --audio` |
| Integrated loudness below the requested target | The gain was limited to keep true peak under -1.5 dBTP | Limit peaks in the mix, or accept it (audio-mastering) |
| Title card missing or `need Pillow` | Pillow not installed | `python -m pip install pillow` |
| Title type is wrong | The built-in font is a placeholder | `--font brand.otf`, or render cards in the design tool and log them as clips |
| `not enough material for role` | The draft never reuses a source frame | Add selects for that role, or widen their in and out |
| Resolve or Premiere cannot relink the EDL | Reel is 8 characters, or the NLE matches on a different field | Set reel names that match the media; enable reading reel or clip names from comments; or export XML from the finishing side |
| OpenTimelineIO: `Transitions can't be at the very beginning of a track` | List starts on a dissolve | Put a few black frames first |
| Beat sheet squeezes a stop-down to one beat | Music grid and preset disagree | Read the printed notes; move the section edge by hand |
| Analyser tempo is half or double | Common for trailer cues with sparse pulse | Pass the composer's tempo (`--bpm`) |
