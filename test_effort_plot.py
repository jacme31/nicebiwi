import math
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from effort_plot import attach_heart_rate_to_segments, extract_heart_rate_samples, plot_effort


class HeartRateTests(unittest.TestCase):
    def test_extract_and_align_namespaced_samples(self) -> None:
        gpx = b"""<gpx xmlns="http://www.topografix.com/GPX/1/1"
            xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1"><trk><trkseg>
            <trkpt lat="0" lon="0"><time>2026-01-01T01:00:00+01:00</time><extensions>
              <gpxtpx:TrackPointExtension><gpxtpx:hr>120</gpxtpx:hr></gpxtpx:TrackPointExtension>
            </extensions></trkpt>
            <trkpt lat="0" lon="0"><time>2026-01-01T00:00:10Z</time><extensions>
              <gpxtpx:hr>140</gpxtpx:hr></extensions></trkpt>
            <trkpt lat="0" lon="0"><time>2026-01-01T00:00:20Z</time><extensions>
              <gpxtpx:hr>nan</gpxtpx:hr></extensions></trkpt>
            </trkseg></trk></gpx>"""
        samples, found = extract_heart_rate_samples(gpx)
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        segments = [
            {"gpxtime_start": start, "gpxtime_end": start + timedelta(seconds=10)},
            {"gpxtime_start": start + timedelta(seconds=11), "gpxtime_end": start + timedelta(seconds=20)},
        ]
        self.assertTrue(found)
        self.assertEqual(attach_heart_rate_to_segments(segments, samples), 1)
        self.assertEqual(segments[0]["heart_rate_bpm"], 130)
        self.assertNotIn("heart_rate_bpm", segments[1])

    def test_missing_times_are_reported_as_unmatched(self) -> None:
        samples, found = extract_heart_rate_samples(b"<gpx><trkpt><extensions><hr>120</hr></extensions></trkpt></gpx>")
        self.assertTrue(found)
        self.assertEqual(samples, [])
        self.assertEqual(attach_heart_rate_to_segments([{}], samples), 0)


class EffortPlotTests(unittest.TestCase):
    def plot(self, segments: list[dict], window: int = 1, include_heart_rate: bool = True):
        return plot_effort(
            segments, title="Effort", distance_label="km", power_label="W",
            slope_label="%", heart_rate_label="bpm", window=window, include_heart_rate=include_heart_rate,
        )

    def test_three_curves_use_segment_midpoints_and_percent_slope(self) -> None:
        fig, axis = self.plot([
            {"distance": 100, "power": 100, "slope_effective": 0.03, "heart_rate_bpm": 120},
            {"distance": 200, "power": 200, "slope_effective": -0.05},
            {"distance": 100, "power": 300, "slope_effective": 0.07, "heart_rate_bpm": 140},
        ])
        self.addCleanup(plt.close, fig)
        self.assertEqual(len(fig.axes), 3)
        self.assertEqual(list(axis.lines[0].get_xdata()), [0.05, 0.2, 0.35])
        self.assertEqual(list(axis.lines[0].get_ydata()), [100, 200, 300])
        self.assertEqual(list(fig.axes[1].lines[0].get_ydata()), [3, -5, 7.000000000000001])
        hr = fig.axes[2].lines[0].get_ydata()
        self.assertEqual(hr[0], 120)
        self.assertTrue(math.isnan(hr[1]))
        self.assertEqual(hr[2], 140)

    def test_two_curves_without_heart_rate_and_smoothing(self) -> None:
        fig, axis = self.plot([
            {"distance": 100, "power": 100, "slope_effective": 0.01},
            {"distance": 100, "power": 200, "slope_effective": 0.03},
            {"distance": 100, "power": 300, "slope_effective": 0.05},
        ], window=3)
        self.addCleanup(plt.close, fig)
        self.assertEqual(len(fig.axes), 2)
        self.assertEqual(list(axis.lines[0].get_ydata()), [150, 200, 250])
        self.assertEqual(list(fig.axes[1].lines[0].get_ydata()), [2, 3, 4])

    def test_missing_required_series_is_not_fabricated(self) -> None:
        with self.assertRaises(ValueError):
            self.plot([{"distance": 100, "power": 100}])

    def test_simulation_excludes_recorded_heart_rate(self) -> None:
        segments = [{"distance": 100, "power": 200, "slope_effective": 0.03, "heart_rate_bpm": 120}]
        fig, axis = self.plot(segments, include_heart_rate=False)
        self.addCleanup(plt.close, fig)
        self.assertEqual(len(fig.axes), 2)
        self.assertEqual([line.get_label() for line in axis.get_legend().get_lines()], ["W", "%"])
        self.assertEqual(segments[0]["heart_rate_bpm"], 120)


class EffortPlotRunModeTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.home = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.home.cleanup)
        with patch.dict(os.environ, {"HOME": cls.home.name}), patch("nicegui.ui.run"):
            cls.app = runpy.run_path(str(Path(__file__).with_name("nicebiwi.py")))

    async def test_chart_includes_heart_rate_only_for_replays(self) -> None:
        segments = [{"distance": 100, "power": 200, "slope_effective": 0.03, "heart_rate_bpm": 120}]
        generate = self.app["generate_plot_effort"]

        async def render(key, plot_fn, **kwargs):
            self.assertEqual(key, "plot_effort_img")
            fig, _ = plot_fn(segments, **kwargs)
            self.addCleanup(plt.close, fig)
            return len(fig.axes)

        for kind, expected_axes in (
            ("replay_no_weather", 3), ("replay_weather", 3),
            ("future_no_weather", 2), ("future_weather", 2),
        ):
            with self.subTest(kind=kind):
                result = []

                async def capture(*args, **kwargs):
                    result.append(await render(*args, **kwargs))

                with patch.dict(generate.__globals__, {
                    "get_active_run": lambda: {"kind": kind}, "_generate_plot": capture,
                }):
                    await generate()
                self.assertEqual(result, [expected_axes])


if __name__ == "__main__":
    unittest.main()
