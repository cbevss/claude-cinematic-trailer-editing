import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cutlist  # noqa: E402

EXAMPLES = ["basic", "intermediate", "advanced"]


def base():
    return {"schema": "trailer-cutlist/1", "fps": "24",
            "media": {"a": {"path": "a.mp4", "reel": "A001", "frames": 100},
                      "m": {"path": "m.wav", "reel": "MUSIC"}},
            "grid": {"bpm": 120},
            "events": [
                {"type": "clip", "media": "a", "src_in": 0, "duration": 24, "sync": "beat"},
                {"type": "title", "text": "SOON", "duration": 24, "sync": "beat"}],
            "audio": [{"media": "m", "record_in": 0, "src_in": 0, "duration": 48}]}


def messages(data):
    report = cutlist.validate(data)
    return " | ".join(report.errors), " | ".join(report.warnings)


def test_clean_list_has_no_findings():
    assert messages(base()) == ("", "")


@pytest.mark.parametrize("change, expected", [
    (lambda d: d["events"][0].update(src_in=90), "reads to source frame 114"),
    (lambda d: d["events"][0].update(media="zz"), "unknown media"),
    (lambda d: d["events"][0].update(duration=1.5), "whole number of frames"),
    (lambda d: d["media"]["a"].update(reel="LONGREEL9"), "CMX 3600 reel field"),
    (lambda d: d.update(target_frames=50), "target_frames is 50 (-2)"),
    (lambda d: d.update(drop_frame=True), "drop-frame timecode exists only"),
    (lambda d: d["media"]["a"].update(start_tc="10:00:00:30"), "start_tc"),
    (lambda d: d["events"][1].update(stopdown=True), "music on A1 plays for 24 frame(s)"),
    (lambda d: d["audio"][0].update(duration=60), "after the picture ends"),
    (lambda d: d["audio"].append({"media": "m", "record_in": 10, "src_in": 0, "duration": 5}), "overlaps audio"),
    (lambda d: d["events"].insert(1, {"type": "clip", "media": "a", "src_in": 0, "duration": 24,
                                      "transition_in": {"type": "dissolve", "frames": 80}}), "longer than the event"),
])
def test_errors(change, expected):
    data = base()
    change(data)
    assert expected in messages(data)[0]


def test_dissolve_needs_a_tail_handle_on_the_outgoing_clip():
    data = base()
    data["events"] = [{"type": "clip", "media": "a", "src_in": 76, "duration": 24},
                      {"type": "clip", "media": "a", "src_in": 0, "duration": 24,
                       "transition_in": {"type": "dissolve", "frames": 6}}]
    data["audio"] = []
    assert "needs 6 more frame(s) of handle" in messages(data)[0]


@pytest.mark.parametrize("duration, offset, warns", [(24, 0, False), (23, -1, False), (25, 1, True), (22, -2, True)])
def test_picture_may_lead_the_beat_by_one_frame_but_not_lag(duration, offset, warns):
    data = base()
    data["events"][0]["duration"] = duration
    data["events"][1]["duration"] = 48 - duration
    assert cutlist.beat_offset(duration, cutlist.grid_points(data), "24") == offset
    assert ("the beat" in messages(data)[1]) is warns


def test_frame_zero_is_not_judged_as_a_beat_cut():
    data = base()
    data["grid"]["offset_seconds"] = 0.25
    data["events"][0]["duration"] = 18
    data["events"][1]["duration"] = 30
    assert messages(data) == ("", "")


def test_lines_and_effects_may_overlap_on_their_own_tracks():
    data = base()
    data["audio"] += [{"media": "m", "track": t, "record_in": 10, "src_in": 0, "duration": 20} for t in ("A2", "A3")]
    assert messages(data)[0] == ""


def test_title_reading_time_uses_the_house_rate():
    assert cutlist.reading_frames("SOON", "24") == 20                       # 5/6 s floor
    assert cutlist.reading_frames("NORTHLIGHT\nCOMING SOON", "24") == 36    # 22 characters at 15 cps
    data = base()
    data["events"][1]["text"] = "A VERY LONG LINE OF CARD COPY THAT NOBODY CAN FINISH"
    assert "reading it needs about" in messages(data)[1]


def test_flash_limit():
    data = base()
    data["audio"] = []
    shot = {"type": "clip", "media": "a", "src_in": 0, "duration": 2, "section": "micro-montage"}
    black = {"type": "black", "duration": 2}
    data["events"] = [shot] + [item for _ in range(4) for item in (dict(black), dict(shot))]
    assert "4 black flashes within one second" in messages(data)[1]
    data["events"] = data["events"][:7]
    assert "black flashes" not in messages(data)[1]


@pytest.mark.parametrize("name", EXAMPLES)
def test_example_cut_lists_are_clean_and_match_the_schema(name):
    jsonschema = pytest.importorskip("jsonschema")
    data = cutlist.load(ROOT / "examples" / name / "cutlist.json")
    schema = json.loads((ROOT / "templates" / "cutlist.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.validate(data, schema)
    report = cutlist.validate(data)
    assert report.errors == [] and report.warnings == []
    broken = copy.deepcopy(data)
    broken["events"][0]["duration"] = 0
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(broken, schema)


def test_load_rejects_other_files(tmp_path):
    path = tmp_path / "x.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(cutlist.CutListError):
        cutlist.load(path)
    assert cutlist.main(["validate", str(path)]) == 2
