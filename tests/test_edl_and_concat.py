import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cutlist  # noqa: E402
import make_concat  # noqa: E402
import make_edl  # noqa: E402
import timecode as tc  # noqa: E402

DATA = {
    "schema": "trailer-cutlist/1", "title": "KNOWN ANSWER", "fps": "24", "record_start": "01:00:00:00",
    "media": {"a": {"path": "rushes/a.mov", "reel": "A001", "start_tc": "10:00:00:00"},
              "b": {"path": "b.mov", "reel": "B002"}, "m": {"path": "cue.wav", "reel": "MUSIC"}},
    "events": [
        {"type": "clip", "media": "a", "src_in": 24, "duration": 48},
        {"type": "clip", "media": "b", "src_in": 100, "duration": 36, "transition_in": {"type": "dissolve", "frames": 12}},
        {"type": "black", "duration": 12},
    ],
    "audio": [{"media": "m", "track": "A1", "record_in": 0, "src_in": 0, "duration": 96},
              {"media": "m", "track": "A2", "record_in": 48, "src_in": 0, "duration": 24}],
}

EXPECTED = """TITLE: KNOWN ANSWER
FCM: NON-DROP FRAME

001  A001     V     C        10:00:01:00 10:00:03:00 01:00:00:00 01:00:02:00
* FROM CLIP NAME: a.mov
002  MUSIC    A     C        00:00:00:00 00:00:04:00 01:00:00:00 01:00:04:00
* FROM CLIP NAME: cue.wav
003  A001     V     C        10:00:03:00 10:00:03:00 01:00:02:00 01:00:02:00
003  B002     V     D    012 00:00:04:04 00:00:05:16 01:00:02:00 01:00:03:12
* FROM CLIP NAME: a.mov
* TO CLIP NAME: b.mov
004  MUSIC    A2    C        00:00:00:00 00:00:01:00 01:00:02:00 01:00:03:00
* FROM CLIP NAME: cue.wav
005  BL       V     C        00:00:00:00 00:00:00:12 01:00:03:12 01:00:04:00
* """


def test_edl_known_answer():
    text = make_edl.build_edl(DATA)
    assert text == EXPECTED.rsplit("\n* ", 1)[0] + "\n"


def test_edl_columns():
    line = make_edl.event_line(7, "A001", "V", ["00:00:00:00"] * 4, dissolve=8)
    assert line[:3] == "007" and line[5:13] == "A001    " and line[14:19] == "V    "
    assert line[20:29] == "D    008 " and line[29:40] == "00:00:00:00"


def test_drop_frame_list_header_and_labels():
    data = {**DATA, "fps": "30000/1001", "drop_frame": True, "record_start": "01:00:59;00",
            "media": {**DATA["media"], "a": {"path": "a.mov", "reel": "A001"}}}
    text = make_edl.build_edl(data, audio=False)
    assert "FCM: DROP FRAME" in text
    # record 01:00:59;00 plus 48 frames passes the skipped labels ;00 and ;01
    assert "01:00:59;00 01:01:00;20" in text
    assert ";" not in make_edl.build_edl(data, audio=False, colon=True).split("\n", 3)[3]


def test_third_audio_track_reads_back():
    data = {**DATA, "audio": [*DATA["audio"], {"media": "m", "track": "A3", "record_in": 50, "src_in": 0, "duration": 9}]}
    text = make_edl.build_edl(data)
    assert "MUSIC    A3    C        00:00:00:00 00:00:00:09 01:00:02:02 01:00:02:11" in text
    otio = pytest.importorskip("opentimelineio")
    pytest.importorskip("otio_cmx3600_adapter")
    timeline = otio.adapters.read_from_string(text, "cmx_3600", rate=24)
    assert {t.name for t in timeline.tracks} == {"V", "A1", "A2", "A3"}


def test_edl_event_limit():
    data = {**DATA, "audio": [], "events": [{"type": "black", "duration": 1}] * 1000}
    with pytest.raises(ValueError, match="999"):
        make_edl.build_edl(data)


@pytest.mark.parametrize("name, fps", [("basic", 24), ("intermediate", 24), ("advanced", 30000 / 1001)])
def test_committed_edl_matches_cut_list_and_reads_back(name, fps):
    folder = ROOT / "examples" / name
    edl = next(folder.glob("*.edl"))
    data = cutlist.load(folder / "cutlist.json")
    assert edl.read_text(encoding="utf-8") == make_edl.build_edl(data)
    otio = pytest.importorskip("opentimelineio")
    pytest.importorskip("otio_cmx3600_adapter")
    timeline = otio.adapters.read_from_string(edl.read_text(encoding="utf-8"), "cmx_3600", rate=fps)
    tracks = {t.name: t for t in timeline.tracks}
    assert int(tracks["V"].duration().value) == cutlist.total_frames(data)
    for name_, track in tracks.items():
        if name_ != "V":   # leading offsets are not part of an OTIO track's duration, so count clips
            clips = [int(c.duration().value) for c in track if isinstance(c, otio.schema.Clip)]
            assert clips == [a["duration"] for a in data["audio"] if a.get("track", "A1") == name_]


def test_record_timecodes_are_contiguous_in_committed_edls():
    for name, fps, drop in (("basic", "24", False), ("advanced", "30000/1001", True)):
        text = next((ROOT / "examples" / name).glob("*.edl")).read_text(encoding="utf-8")
        ends = None
        for line in text.splitlines():
            parts = line.split()
            if parts and parts[0].isdigit() and parts[2] == "V" and parts[-2] != parts[-1]:
                start = tc.timecode_to_frames(parts[-2], fps, drop)
                assert ends is None or start == ends, line
                ends = tc.timecode_to_frames(parts[-1], fps, drop)


def test_concat_script_known_answer(tmp_path):
    data = {"fps": "24000/1001", "media": {"a": {"path": "it's a.mov"}},
            "events": [{"type": "clip", "media": "a", "src_in": 1, "duration": 24}]}
    text = make_concat.inpoint_script(data, tmp_path, tmp_path)
    # inpoint rounds up (1/23.976 = 0.0417083...), outpoint sits half a frame early
    assert text == ("ffconcat version 1.0\nfile 'it'\\''s a.mov'\ninpoint 0.041709\n"
                    "outpoint 1.021855\nduration 1.001000\n")


@pytest.mark.parametrize("event", [
    {"type": "black", "duration": 4},
    {"type": "clip", "media": "a", "src_in": 0, "duration": 4, "transition_in": {"type": "dissolve", "frames": 2}},
])
def test_concat_inpoint_mode_refuses_what_it_cannot_do(tmp_path, event):
    with pytest.raises(ValueError):
        make_concat.inpoint_script({"fps": "24", "media": {"a": {"path": "a.mov"}}, "events": [event]},
                                   tmp_path, tmp_path)


def test_segments_script_needs_one_file_per_event():
    with pytest.raises(ValueError):
        make_concat.segments_script(DATA, ["000.mp4"])
    text = make_concat.segments_script(DATA, ["000.mp4", "001.mp4", "002.mp4"])
    assert text.count("\nfile ") == 3 and "duration 1.500000" in text
