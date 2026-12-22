# Compatibility

Statuses: **Tested** (run here), **Documented, not tested** (from documentation), **Conceptual** (reasoned, neither run nor documented). Test machine: Windows 11, Python 3.13, FFmpeg 9.1 (build n9.1-55 of 2026-12-21), checked 2026-12-22.

| Item | Status | Version or note |
|---|---|---|
| Planning, validation, EDL and concat script generation | Tested | Python 3.13, standard library only |
| Python 3.10 to 3.12 | Conceptual | no 3.13-only syntax intended; not run |
| Render, dissolve, mix, frame verification | Tested | FFmpeg 9.1; sources H.264 8-bit 4:2:0 |
| Older FFmpeg releases | Conceptual | uses trim, xfade, concat, adelay, amix normalize, -fps_mode |
| Concat inpoint mode, intra H.264 at 23.976 | Tested | FFmpeg 9.1 |
| Concat inpoint mode, ProRes 422 and DNxHR SQ | Tested | FFmpeg 9.1, MOV, 1280x720 at 23.976; 232 of 232 frames each |
| Concat inpoint mode, long-GOP sources | Tested | wrong output, refused by default |
| Timeline rates 24, 23.976, 25, 29.97 drop-frame, 30, 59.94 | Tested | rendered and every frame verified; drop-frame at 59.94 in unit tests only |
| Beat list with a moving tempo | Tested | synthetic beat times with a late first beat and a gradual slowdown |
| Synthetic test media and cue | Tested | NumPy 2.5.5 |
| Title cards | Tested | Pillow 13.0.0 built-in font |
| Tension plot | Tested | matplotlib 3.11.2 |
| Beat timeline from audio-beat-analysis | Tested | one synthesised 96 bpm cue analysed and fed to beatsheet.py; downbeat confidence was low |
| EDL read back with OpenTimelineIO | Tested | OpenTimelineIO 0.18.1, otio-cmx3600-adapter 1.0.0 |
| EDL import into DaVinci Resolve, Premiere Pro, Avid | Conceptual | not imported |
| Linux and macOS | Conceptual | pathlib and UTF-8 throughout; CI runs the tests without FFmpeg |
| Vertical raster | Tested | 360x640, 60 s at 25 fps; set `resolution`; reframing is not automated |
| HDR or 10-bit sources | Conceptual | the renderer outputs 8-bit 4:2:0 and does no colour conversion |
