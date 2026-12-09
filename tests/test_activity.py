import pytest

from ml.activity import activity_windows, summarize_activity


@pytest.mark.parametrize(("length", "expected"), [
    (0, []), (1, [(0, 1)]), (4, [(0, 4)]), (6, [(0, 4), (2, 6)]),
    (9, [(0, 4), (2, 6), (4, 8), (6, 9)]),
])
def test_activity_window_stride_and_tail(length, expected):
    assert list(activity_windows(length, 1)) == expected


def test_activity_merges_only_consecutive_windows_and_counts_overlap_once():
    # These inputs exercise aggregation without running the checkpoint.
    def segment(start, **hits):
        return {
            "start_seconds": start, "end_seconds": start + 4,
            "instruments": [{"instrument": name, "score": score} for name, score in hits.items()],
        }

    segments = [
        segment(0, sitar=0.6, tabla=0.9),
        segment(2, sitar=0.8, violin=0.7),
        segment(4),
        segment(6, sitar=0.5),
    ]
    activity = summarize_activity(segments)
    assert activity["segments"] == segments
    assert [
        (hit["instrument"], hit["start_seconds"], hit["end_seconds"], hit["segment_count"])
        for hit in activity["timeline"]
    ] == [("sitar", 0, 6, 2), ("tabla", 0, 4, 1), ("violin", 2, 6, 1), ("sitar", 6, 10, 1)]
    dominant = activity["dominant_instrument"]
    assert dominant["instrument"] == "sitar"
    assert dominant["active_seconds"] == 10
    assert dominant["score_seconds"] == pytest.approx(6.4)
    assert activity["families"][1]["instruments"] == ["sitar", "violin"]
    assert activity["families"][1]["active_seconds"] == 10
    assert summarize_activity([segment(0)])["dominant_instrument"] is None
