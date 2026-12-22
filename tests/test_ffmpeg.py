"""End to end with FFmpeg: render from long-GOP sources and check every frame."""
import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
                                reason="FFmpeg and ffprobe are not on PATH")

SPEC = {"fps": "24000/1001", "size": [320, 180],
        "clips": [{"name": "a", "frames": 90}, {"name": "b", "frames": 90},
                  {"name": "i", "frames": 90, "codec": "intra", "number": 1}],
        "music": {"name": "cue", "bpm": 120, "sections": [
            {"label": "x", "bars": 1, "layers": ["drone", "pulse"]},
            {"label": "s", "bars": 0.5, "layers": []},
            {"label": "y", "bars": 1, "layers": ["hit", "drums"]}]},
        "effects": []}

CUT = {"schema": "trailer-cutlist/1", "fps": "24000/1001", "resolution": [320, 180],
       "media": {"a": {"path": "a.mp4", "code": 1, "reel": "A001", "frames": 90},
                 "b": {"path": "b.mp4", "code": 2, "reel": "B001", "frames": 90},
                 "m": {"path": "cue.wav", "reel": "MUSIC"}},
       "events": [{"type": "clip", "media": "a", "src_in": 49, "duration": 23},
                  {"type": "clip", "media": "b", "src_in": 7, "duration": 24,
                   "transition_in": {"type": "dissolve", "frames": 8}},
                  {"type": "black", "duration": 12, "stopdown": True},
                  {"type": "title", "text": "SOON", "duration": 24},
                  {"type": "clip", "media": "a", "src_in": 1, "duration": 11},
                  {"type": "black", "duration": 2}],
       "audio": [{"media": "m", "record_in": 0, "src_in": 0, "duration": 47, "fade_out": 1},
                 {"media": "m", "record_in": 59, "src_in": 72, "duration": 37}]}


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    pytest.importorskip("numpy")
    import make_test_media
    out = tmp_path_factory.mktemp("media")
    make_test_media.generate(SPEC, out, "ffmpeg")
    return out


def test_render_is_frame_exact_and_stopdown_is_silent(media, tmp_path):
    pytest.importorskip("PIL")
    np = pytest.importorskip("numpy")
    import render_assembly
    out = tmp_path / "cut.mp4"
    result = render_assembly.render(copy.deepcopy(CUT), media, out, work=tmp_path / "work")
    assert result["frames"] == 96
    assert render_assembly.verify_codes(CUT, out) == []
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(tmp_path / "work" / "mix.wav"), "-ac", "1",
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    mix = np.frombuffer(raw, np.float32)
    at = lambda frame: render_assembly.samples_at(frame, "24000/1001")  # noqa: E731
    assert len(mix) == at(96)
    assert np.abs(mix[at(47):at(59)]).max() == 0.0
    assert np.abs(mix[at(59):at(62)]).max() > 0.1


def test_verifier_catches_a_one_frame_slip(media, tmp_path):
    pytest.importorskip("PIL")
    import render_assembly
    out = tmp_path / "cut.mp4"
    render_assembly.render(copy.deepcopy(CUT), media, out)
    wrong = copy.deepcopy(CUT)
    wrong["events"][4]["src_in"] += 1
    assert len(render_assembly.verify_codes(wrong, out)) == 11


def test_probe_rejects_wrong_rate_and_short_media(media):
    import cutlist
    data = copy.deepcopy(CUT)
    data["fps"] = "24"
    data["events"][0]["src_in"] = 80
    del data["media"]["a"]["frames"]
    report = cutlist.Report()
    cutlist.validate_probe(data, media, report)
    text = " | ".join(report.errors)
    assert "conform it to 24" in text and "needs" in text


def test_probe_rejects_variable_frame_rate(media, tmp_path):
    import cutlist
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(media / "a.mp4"), "-vf", "select='lt(n,45)+not(mod(n,3))'",
                    "-fps_mode", "vfr", str(tmp_path / "v.mp4")], check=True)
    data = {"schema": "trailer-cutlist/1", "fps": "24000/1001", "media": {"v": {"path": "v.mp4"}},
            "events": [{"type": "clip", "media": "v", "src_in": 0, "duration": 10}]}
    report = cutlist.Report()
    cutlist.validate_probe(data, tmp_path, report)
    assert "variable frame rate" in " | ".join(report.errors)


def test_mono_lines_keep_their_level(tmp_path):
    import render_assembly
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=1000:duration=2:sample_rate=48000",
                    str(tmp_path / "vo.wav")], check=True)
    data = {"fps": "24", "media": {"vo": {"path": "vo.wav"}}, "events": [{"type": "black", "duration": 48}],
            "audio": [{"media": "vo", "track": "A3", "record_in": 0, "src_in": 0, "duration": 48}]}
    mix = render_assembly.Renderer(data, tmp_path, tmp_path, "ffmpeg").mix_audio()
    source = render_assembly.measure_loudness("ffmpeg", tmp_path / "vo.wav")
    assert abs(render_assembly.measure_loudness("ffmpeg", mix)["true_peak_dbtp"] - source["true_peak_dbtp"]) < 0.2


@pytest.mark.parametrize("fps", ["25", "30", "60000/1001"])
def test_other_rates_render_frame_exact(tmp_path, fps):
    pytest.importorskip("numpy")
    import make_test_media
    import render_assembly
    make_test_media.generate({"fps": fps, "size": [320, 180], "clips": [{"name": "a", "frames": 80}]}, tmp_path, "ffmpeg")
    data = {"schema": "trailer-cutlist/1", "fps": fps, "resolution": [320, 180],
            "media": {"a": {"path": "a.mp4", "code": 1}},
            "events": [{"type": "clip", "media": "a", "src_in": a, "duration": n} for a, n in [(50, 30), (3, 7), (31, 19)]]
            + [{"type": "black", "duration": 5}]}
    render_assembly.render(data, tmp_path, tmp_path / "cut.mp4")
    assert render_assembly.verify_codes(data, tmp_path / "cut.mp4") == []


def test_concat_inpoint_is_exact_for_intra_and_refused_for_long_gop(media, tmp_path, capsys):
    import make_concat
    import render_assembly
    data = {"schema": "trailer-cutlist/1", "fps": "24000/1001", "resolution": [320, 180],
            "media": {"i": {"path": "i.mp4", "code": 1}},
            "events": [{"type": "clip", "media": "i", "src_in": a, "duration": n}
                       for a, n in [(1, 11), (50, 1), (2, 7), (33, 24), (89, 1), (0, 5)]]}
    cut = tmp_path / "c.json"
    cut.write_text(json.dumps(data), encoding="utf-8")
    script = tmp_path / "c.ffconcat"
    assert make_concat.main([str(cut), "--media-root", str(media), "--out", str(script)]) == 0
    out = tmp_path / "c.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(script),
                    "-c:v", "libx264", "-crf", "18", "-fps_mode", "passthrough", str(out)], check=True)
    assert render_assembly.verify_codes(data, out) == []
    data["media"]["i"]["path"] = "a.mp4"
    cut.write_text(json.dumps(data), encoding="utf-8")
    assert make_concat.main([str(cut), "--media-root", str(media), "--out", str(script)]) == 2
    assert "non-keyframes" in capsys.readouterr().err


def test_contact_sheet(media, tmp_path):
    pytest.importorskip("PIL")
    import contact_sheet
    import render_assembly
    out = tmp_path / "cut.mp4"
    render_assembly.render(copy.deepcopy(CUT), media, out)
    sheet = tmp_path / "sheet.jpg"
    contact_sheet.build(CUT, out, sheet)
    from PIL import Image
    assert Image.open(sheet).width == 960
