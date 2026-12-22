import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import beatsheet  # noqa: E402
import cutlist  # noqa: E402
import draft_cutlist  # noqa: E402
import tension  # noqa: E402
import timecode as tc  # noqa: E402

INTER = ROOT / "examples" / "intermediate"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", list(beatsheet.load_presets()))
@pytest.mark.parametrize("fps", ["24", "23.976", "29.97"])
def test_every_preset_fills_its_runtime_exactly(name, fps):
    duration = beatsheet.DEFAULT_DURATIONS[name]
    music = beatsheet.constant_grid(96, duration)
    sheet = beatsheet.build(beatsheet.load_presets()[name], duration, fps, music, name)
    sections = sheet["sections"]
    assert sections[0]["start_frame"] == 0
    assert sections[-1]["end_frame"] == sheet["duration_frames"] == tc.seconds_to_frame(duration, fps, "nearest")
    for a, b in zip(sections, sections[1:]):
        assert a["end_frame"] == b["start_frame"] and a["end_frame"] > a["start_frame"]


def test_edges_land_on_music():
    music = beatsheet.constant_grid(96, 30)
    sheet = beatsheet.build(beatsheet.load_presets()["teaser-30"], 30, 24, music)
    beats = [round(b["time"], 6) for b in music["beats"]]
    assert all(s["start_seconds"] in beats for s in sheet["sections"])


def test_music_section_change_wins_over_the_preset():
    music = beatsheet.constant_grid(120, 15)
    plain = beatsheet.build(beatsheet.load_presets()["teaser-15"], 15, 24, music)
    target = plain["sections"][2]["start_seconds"] + 1.0
    music["sections"] = [{"time": target}]
    moved = beatsheet.build(beatsheet.load_presets()["teaser-15"], 15, 24, music)
    assert moved["sections"][2]["start_seconds"] == target
    assert moved["sections"][2]["snapped_to"] == "section"


def test_too_short_for_preset():
    with pytest.raises(ValueError, match="too short"):
        beatsheet.build(beatsheet.load_presets()["trailer-60"], 8, 24)


def test_cut_times_accelerate_and_leave_no_sliver():
    edges = draft_cutlist.cut_times(0.0, 10.0, [2.0, 0.5], [i * 0.25 for i in range(60)])
    lengths = [b - a for a, b in zip(edges, edges[1:])]
    assert edges[0] == 0 and edges[-1] == 10.0
    assert lengths[0] == 2.0 and lengths[-1] <= 0.75 and min(lengths) >= 0.25
    assert all(x >= y for x, y in zip(lengths, lengths[1:-1]))


def test_committed_draft_is_what_the_script_makes():
    data = draft_cutlist.draft(load(INTER / "beatsheet.json"), load(INTER / "selects.json"))
    assert draft_cutlist.dumps(data) == (INTER / "cutlist.json").read_text(encoding="utf-8")
    used: dict = {}
    for event in data["events"]:
        if event["type"] == "clip":
            frames = set(range(event["src_in"], event["src_in"] + event["duration"]))
            assert not frames & used.setdefault(event["media"], set()), "a source frame is used twice"
            used[event["media"]] |= frames


def test_draft_follows_a_moving_tempo_and_a_late_first_beat():
    """Beats start at 0.37 s and slow down; every cut must still sit on a played half beat."""
    music = beatsheet.constant_grid(96, 30)
    for beat in music["beats"]:
        beat["time"] = 0.37 + beat["time"] * (1 + 0.03 * beat["time"] / 30)
    sheet = beatsheet.build(beatsheet.load_presets()["teaser-30"], 30, 24, music)
    assert sheet["grid"]["beats"][0] == 0.37
    selects = load(INTER / "selects.json")
    selects["effects"] = []
    data = draft_cutlist.draft(sheet, selects)
    report = cutlist.validate(data, music)
    assert report.errors == [] and not [w for w in report.warnings if "the beat" in w]
    played = cutlist.grid_points(data, music)
    cuts = [e["record_in"] for e in cutlist.layout(data) if e.get("sync") == "beat"][1:]
    assert len(cuts) > 20
    assert all(cutlist.beat_offset(cut, played, "24") == 0 for cut in cuts)


def test_shots_are_counted_in_their_own_section_when_edges_floor():
    sheet = beatsheet.build(beatsheet.load_presets()["teaser-30"], 30, "23.976", beatsheet.constant_grid(110, 30))
    data = draft_cutlist.draft(sheet, {**load(INTER / "selects.json"), "fps": "23.976", "effects": []})
    rows = {r["name"]: r["shots"] for r in tension.measure(data, sheet)["sections"]}
    for name, count in rows.items():
        assert count == sum(1 for e in data["events"] if e["type"] == "clip" and e["section"] == name)


def test_draft_says_which_role_ran_out():
    selects = load(INTER / "selects.json")
    selects["selects"] = [s for s in selects["selects"] if s["role"] != ["cold-open"]]
    with pytest.raises(ValueError, match="cold-open"):
        draft_cutlist.draft(load(INTER / "beatsheet.json"), selects)


def test_example_beat_sheet_is_reproducible_from_the_synthesiser():
    pytest.importorskip("numpy")
    import make_test_media
    spec = load(INTER / "media-spec.json")
    _, timeline = make_test_media.synth_music(spec["music"])
    sheet = beatsheet.build(beatsheet.load_presets()["teaser-30"], 30, 24, timeline, "teaser-30")
    assert sheet == load(INTER / "beatsheet.json")


def test_synthetic_stopdown_is_digital_silence_and_codes_round_trip():
    np = pytest.importorskip("numpy")
    import make_test_media
    spec = load(INTER / "media-spec.json")
    samples, timeline = make_test_media.synth_music(spec["music"])
    stop = next(s for s in timeline["sections"] if s["label"] == "stopdown")
    assert not np.any(samples[stop["sample"]:int(stop["end"] * 48000)])
    for number, frame in [(1, 0), (12, 149), (63, 1023)]:
        image = make_test_media.paint_frame(np, [320, 180], number, frame, 1024)
        assert make_test_media.read_code(image) == (number, frame)


def test_cutting_rate_known_answer():
    times = tension.sample_times(4.0)
    rates = tension.cutting_rate([1.0, 2.0, 3.0], times, 4.0, window=2.0)
    assert rates[times.index(2.125)] == pytest.approx(1.0)     # cuts at 2.0 and 3.0 in 2 s
    assert rates[0] == pytest.approx(1 / 1.125)                # window clipped at the start


def test_planned_curve_interpolates_sections():
    sheet = {"sections": [{"start_seconds": 0, "end_seconds": 2, "intensity": [0.0, 1.0]}]}
    assert tension.planned_curve(sheet, [0.5, 1.5, 3.0]) == [0.25, 0.75, 0.0]


def test_early_climax_is_reported():
    events = [{"type": "clip", "media": "a", "src_in": 0, "duration": 6}] * 16
    events.append({"type": "clip", "media": "a", "src_in": 0, "duration": 384})
    result = tension.measure({"fps": "24", "events": events})
    assert any("first half" in f for f in result["findings"])


def test_wav_levels(tmp_path):
    import wave
    path = tmp_path / "s.wav"
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes((16384).to_bytes(2, "little", signed=True) * 4000 + bytes(8000))
    loud, quiet = tension.wav_levels(path, [0.125, 0.625])
    assert loud == pytest.approx(-6.02, abs=0.05) and quiet == -120.0


def test_timecode_cli():
    done = subprocess.run([sys.executable, str(SCRIPTS / "timecode.py"), "tc", "1800", "--fps", "29.97", "--drop"],
                          capture_output=True, text=True)
    assert done.returncode == 0 and done.stdout.strip() == "00:01:00;02"


@pytest.mark.parametrize("script", sorted(
    [p for p in SCRIPTS.glob("*.py") if p.name != "validate.py"]
    + [ROOT / "examples" / "advanced" / name for name in ("build_cutlist.py", "concat_accuracy.py")]),
    ids=lambda p: p.name)
def test_help_exits_zero(script):
    done = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True)
    assert done.returncode == 0 and "usage" in done.stdout.lower()


def test_example_cut_list_show(capsys):
    assert cutlist.main(["show", str(ROOT / "examples" / "basic" / "cutlist.json")]) == 0
    assert "total 288 frames = 12.000 s" in capsys.readouterr().out
