"""Heart-rate alignment and combined effort chart."""

from bisect import bisect_left, bisect_right
from datetime import datetime, timezone
import math
from typing import Any
import xml.etree.ElementTree as ET

import matplotlib.pyplot as plt


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def extract_heart_rate_samples(gpx_bytes: bytes) -> tuple[list[tuple[datetime, float]], bool]:
    root = ET.fromstring(gpx_bytes)
    samples: list[tuple[datetime, float]] = []
    found = False
    for point in root.iter():
        if point.tag.rsplit("}", 1)[-1].lower() != "trkpt":
            continue
        time_node = next(
            (child for child in point if child.tag.rsplit("}", 1)[-1].lower() == "time"),
            None,
        )
        for node in point.iter():
            if node.tag.rsplit("}", 1)[-1].lower() not in {
                "hr", "heartrate", "heartratebpm", "heart_rate", "heart_rate_bpm",
            }:
                continue
            found = True
            value_text = node.text
            if not value_text or not value_text.strip():
                value_node = next((child for child in node if child.tag.rsplit("}", 1)[-1].lower() == "value"), None)
                value_text = value_node.text if value_node is not None else None
            if not value_text or time_node is None or not time_node.text:
                continue
            try:
                value = float(value_text.strip())
                sample_time = datetime.fromisoformat(time_node.text.strip().replace("Z", "+00:00"))
            except ValueError:
                continue
            if math.isfinite(value) and value > 0:
                samples.append((_utc(sample_time), value))
                break
    return sorted(samples, key=lambda sample: sample[0]), found


def attach_heart_rate_to_segments(
    segments: list[dict[str, Any]], samples: list[tuple[datetime, float]],
) -> int:
    sample_times = [sample[0] for sample in samples]
    assigned = 0
    for segment in segments:
        start = segment.get("gpxtime_start")
        end = segment.get("gpxtime_end")
        if not isinstance(start, datetime) or not isinstance(end, datetime):
            continue
        start, end = _utc(start), _utc(end)
        if end < start:
            continue
        first = bisect_left(sample_times, start)
        after_last = bisect_right(sample_times, end)
        values = samples[first:after_last]
        if values:
            segment["heart_rate_bpm"] = sum(value for _, value in values) / len(values)
            assigned += 1
    return assigned


def _smooth(values: list[float], window: int) -> list[float]:
    half = window // 2
    sums = [0.0]
    counts = [0]
    for value in values:
        valid = math.isfinite(value)
        sums.append(sums[-1] + (value if valid else 0.0))
        counts.append(counts[-1] + int(valid))
    result = []
    for index, value in enumerate(values):
        if not math.isfinite(value):
            result.append(math.nan)
            continue
        start = max(0, index - half)
        end = min(len(values), index + half + 1)
        result.append((sums[end] - sums[start]) / (counts[end] - counts[start]))
    return result


def plot_effort(
    segments: list[dict[str, Any]], *, title: str, distance_label: str,
    power_label: str, slope_label: str, heart_rate_label: str, window: int,
    include_heart_rate: bool,
) -> tuple[Any, Any]:
    distances: list[float] = []
    power: list[float] = []
    slope: list[float] = []
    heart_rate: list[float] = []
    distance_m = 0.0
    for segment in segments:
        length = float(segment["distance"])
        if not math.isfinite(length) or length < 0:
            raise ValueError("Invalid segment distance")
        distances.append((distance_m + length / 2) / 1000)
        distance_m += length
        for key, values, factor in (
            ("power", power, 1.0), ("slope_effective", slope, 100.0),
        ):
            value = segment.get(key)
            values.append(float(value) * factor if value is not None else math.nan)
        if include_heart_rate:
            value = segment.get("heart_rate_bpm")
            heart_rate.append(float(value) if value is not None else math.nan)

    if not any(math.isfinite(value) for value in power) or not any(math.isfinite(value) for value in slope):
        raise ValueError("Calculated power or effective slope is unavailable")

    fig, power_axis = plt.subplots(figsize=(12, 5))
    slope_axis = power_axis.twinx()
    power_line, = power_axis.plot(
        distances, _smooth(power, window), color="tab:blue", linewidth=2.2, label=power_label,
    )
    slope_line, = slope_axis.plot(
        distances, _smooth(slope, window), color="tab:green", linestyle="--", linewidth=1.6, label=slope_label,
    )
    lines = [power_line, slope_line]
    power_axis.set_xlabel(distance_label)
    power_axis.set_ylabel(power_label, color="tab:blue")
    slope_axis.set_ylabel(slope_label, color="tab:green")
    if any(math.isfinite(value) for value in heart_rate):
        heart_axis = power_axis.twinx()
        heart_axis.spines["right"].set_position(("axes", 1.16))
        heart_line, = heart_axis.plot(
            distances, _smooth(heart_rate, window), color="tab:red", linestyle=":", linewidth=1.6,
            label=heart_rate_label,
        )
        heart_axis.set_ylabel(heart_rate_label, color="tab:red")
        lines.append(heart_line)
    power_axis.set_title(title)
    power_axis.grid(True, alpha=0.3)
    power_axis.legend(handles=lines, loc="best")
    fig.tight_layout()
    return fig, power_axis
