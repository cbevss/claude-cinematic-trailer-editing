import sys
from fractions import Fraction
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import timecode as tc  # noqa: E402

NTSC = Fraction(30000, 1001)


@pytest.mark.parametrize("frame, label", [
    (0, "00:00:00;00"), (1799, "00:00:59;29"), (1800, "00:01:00;02"), (3596, "00:01:59;28"),
    (17981, "00:09:59;29"), (17982, "00:10:00;00"), (107892, "01:00:00;00"), (2589407, "23:59:59;29"),
])
def test_drop_frame_2997_known_answers(frame, label):
    assert tc.frames_to_timecode(frame, NTSC, drop=True) == label
    assert tc.timecode_to_frames(label, NTSC, drop=True) == frame


@pytest.mark.parametrize("frame, label", [
    (3599, "00:00:59;59"), (3600, "00:01:00;04"), (35964, "00:10:00;00"), (215784, "01:00:00;00"),
])
def test_drop_frame_5994_known_answers(frame, label):
    assert tc.frames_to_timecode(frame, "59.94", drop=True) == label
    assert tc.timecode_to_frames(label, "59.94", drop=True) == frame


def test_non_drop_2398_counts_24_and_drifts_from_the_clock():
    assert tc.frames_to_timecode(86400, "23.976") == "01:00:00:00"
    assert tc.frame_to_seconds(86400, "23.976") == pytest.approx(3603.6)


def test_every_drop_frame_number_round_trips_over_an_hour():
    for frame in range(0, 107893, 1):
        assert tc.timecode_to_frames(tc.frames_to_timecode(frame, NTSC, True), NTSC, True) == frame


def test_skipped_labels_and_wrong_rates_are_rejected():
    with pytest.raises(ValueError):
        tc.timecode_to_frames("00:01:00;00", NTSC, drop=True)
    assert tc.timecode_to_frames("00:10:00;00", NTSC, drop=True) == 17982
    with pytest.raises(ValueError):
        tc.frames_to_timecode(10, 24, drop=True)


def test_cut_frames_come_from_absolute_time():
    # 120 bpm at 23.976: a beat is 11.988 frames. Adding a rounded 12 each beat drifts.
    frames = [tc.seconds_to_frame(i * 0.5, "23.976") for i in range(201)]
    assert frames[1] == 11 and frames[200] == 2397
    assert 200 * 12 - frames[200] == 3
    for i, frame in enumerate(frames):
        lead = i * 0.5 - tc.frame_to_seconds(frame, "23.976")
        assert -1e-6 <= lead < 1001 / 24000
