import csv
import io
import unittest

from segment_export import segments_to_csv


class SegmentExportTests(unittest.TestCase):
    def test_columns_and_end_of_segment_cumulative_values(self) -> None:
        content = segments_to_csv([
            {
                "distance": 10.5, "time_s": 2.5, "bearing": 90, "slope": 0.05,
                "slope_terrain": 0.04, "power": -42.5, "speed_m_s": 4.2,
                "sensor_power_w": 0, "heart_rate_bpm": 120, "slope_wind": 0.01,
                "slope_effective": 0.05, "tws": 3, "tws_10m": 4, "twd": 180,
                "gust": 5, "gust_10m": 6, "headwind": -2, "wind_along": -2.2,
                "gust_along": -3, "crosswind": 1.5, "is_headwind": False,
            },
            {"distance": 21.25, "time_s": 3.75, "power": 180, "is_headwind": True},
        ])
        reader = csv.DictReader(io.StringIO(content.decode("utf-8")))
        rows = list(reader)
        self.assertEqual(reader.fieldnames, [
            "distance_m", "elapsed_time_s", "bearing", "slope", "slope_terrain",
            "power", "speed_m_s", "sensor_power_w", "heart_rate_bpm", "slope_wind",
            "slope_effective", "tws", "tws_10m", "twd", "gust", "gust_10m",
            "headwind", "wind_along", "gust_along", "crosswind", "is_headwind",
        ])
        self.assertEqual(len(rows), 2)
        self.assertEqual((rows[0]["distance_m"], rows[0]["elapsed_time_s"]), ("10.5", "2.5"))
        self.assertEqual((rows[1]["distance_m"], rows[1]["elapsed_time_s"]), ("31.75", "6.25"))
        self.assertEqual((rows[0]["power"], rows[0]["slope"]), ("-42.5", "0.05"))
        self.assertEqual((rows[0]["sensor_power_w"], rows[0]["is_headwind"]), ("0", "False"))
        self.assertEqual((rows[1]["heart_rate_bpm"], rows[1]["sensor_power_w"]), ("", ""))
        self.assertEqual(rows[1]["is_headwind"], "True")

    def test_invalid_cumulative_inputs_raise_instead_of_fabricating_data(self) -> None:
        for invalid in (None, float("inf"), float("nan"), -1):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "Segment 2: invalid time_s"):
                segments_to_csv([{"distance": 1, "time_s": 1}, {"distance": 2, "time_s": invalid}])
        with self.assertRaisesRegex(ValueError, "invalid distance"):
            segments_to_csv([{"time_s": 1}])
        with self.assertRaisesRegex(ValueError, "No segments"):
            segments_to_csv([])


if __name__ == "__main__":
    unittest.main()
