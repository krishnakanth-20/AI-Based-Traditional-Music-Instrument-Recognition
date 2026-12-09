"""Summaries of thresholded instrument detections on the recording clock."""

from collections import defaultdict


WINDOW_SECONDS = 4
STRIDE_SECONDS = 2
MAX_SEGMENT_LABELS = 50
INSTRUMENT_FAMILIES = {"sitar": "strings", "violin": "strings", "tabla": "percussion"}


def activity_windows(length, sample_rate):
    """Use fixed-stride starts and clip only the trailing window when needed."""
    window = WINDOW_SECONDS * sample_rate
    for start in range(0, length, STRIDE_SECONDS * sample_rate):
        end = min(start + window, length)
        yield start, end
        if end == length:
            break


def activity_metrics(windows):
    """Integrate the strongest detection in each span once across overlaps."""
    boundaries = sorted({time for start, end, _ in windows for time in (start, end)})
    active = weighted = 0.0
    for left, right in zip(boundaries, boundaries[1:]):
        score = max((score for start, end, score in windows if start <= left < end), default=0)
        if score:
            active += right - left
            weighted += (right - left) * score
    return {
        "active_seconds": active,
        "score_seconds": weighted,
        "peak_score": max(score for _, _, score in windows),
    }


def summarize_activity(segments):
    intervals = defaultdict(list)
    detections = defaultdict(list)
    previous = {}
    for index, segment in enumerate(segments):
        start, end = segment["start_seconds"], segment["end_seconds"]
        for hit in segment["instruments"]:
            instrument, score = hit["instrument"], hit["score"]
            detections[instrument].append((start, end, score))
            runs = intervals[instrument]
            if previous.get(instrument) == index - 1 and start <= runs[-1]["end_seconds"]:
                runs[-1]["end_seconds"] = end
                runs[-1]["peak_score"] = max(runs[-1]["peak_score"], score)
                runs[-1]["segment_count"] += 1
            else:
                runs.append({
                    "instrument": instrument, "start_seconds": start, "end_seconds": end,
                    "peak_score": score, "segment_count": 1,
                })
            previous[instrument] = index

    instruments = [
        {"instrument": instrument, **activity_metrics(windows)}
        for instrument, windows in detections.items()
    ]
    dominant = min(instruments, key=lambda hit: (
        -hit["score_seconds"], -hit["peak_score"], hit["instrument"]
    ), default=None)
    families = defaultdict(list)
    for instrument in detections:
        families[INSTRUMENT_FAMILIES[instrument]].append(instrument)
    return {
        "window_seconds": WINDOW_SECONDS,
        "stride_seconds": STRIDE_SECONDS,
        "segments": segments,
        "timeline": sorted(
            (run for runs in intervals.values() for run in runs),
            key=lambda run: (run["start_seconds"], run["instrument"]),
        ),
        "dominant_instrument": dominant,
        "families": [
            {"family": family, "instruments": sorted(members), **activity_metrics([
                window for member in members for window in detections[member]
            ])}
            for family, members in sorted(families.items())
        ],
    }
