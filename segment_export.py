"""Export raw simulation segments for spreadsheet analysis."""

import csv
import io
import math
from typing import Any


SEGMENT_COLUMNS = (
    "distance_m", "elapsed_time_s", "bearing", "slope", "slope_terrain",
    "power", "speed_m_s", "sensor_power_w", "heart_rate_bpm",
    "slope_wind", "slope_effective", "tws", "tws_10m", "twd",
    "gust", "gust_10m", "headwind", "wind_along", "gust_along",
    "crosswind", "is_headwind",
)


def segments_to_csv(segments: list[dict[str, Any]]) -> bytes:
    if not segments:
        raise ValueError("No segments to export")

    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(SEGMENT_COLUMNS)
    distance_m = 0.0
    elapsed_time_s = 0.0
    for index, segment in enumerate(segments, start=1):
        increments = []
        for key in ("distance", "time_s"):
            try:
                value = float(segment[key])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"Segment {index}: invalid {key}") from exc
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"Segment {index}: invalid {key}")
            increments.append(value)
        distance_m += increments[0]
        elapsed_time_s += increments[1]
        if not math.isfinite(distance_m) or not math.isfinite(elapsed_time_s):
            raise ValueError(f"Segment {index}: cumulative distance or time is not finite")
        writer.writerow([distance_m, elapsed_time_s, *(segment.get(key) for key in SEGMENT_COLUMNS[2:])])
    return output.getvalue().encode("utf-8")
