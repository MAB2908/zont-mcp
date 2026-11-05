"""
Модульные тесты базовых функций zont-mcp: декодер дельта-массивов,
прореживание рядов, сокрытие секретов, декодирование температур режимов (g2dk).
Запуск из корня проекта:  .venv/Scripts/python.exe -m unittest discover tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tools.config import SECRET_FIELDS, _redact
from tools.history import _decode_timeseries, _thin_points


class TestDecodeTimeseries(unittest.TestCase):
    def test_single_segment(self):
        raw = [[1730000000, 21.5], [-60, 21.6], [-60, 21.7]]
        self.assertEqual(_decode_timeseries(raw),
                         [(1730000000, 21.5), (1730000060, 21.6), (1730000120, 21.7)])

    def test_multi_segment(self):
        raw = [[1730000000, 30.0], [-60, 31.0], [1730003600, 40.0], [-60, 41.0]]
        self.assertEqual(_decode_timeseries(raw),
                         [(1730000000, 30.0), (1730000060, 31.0),
                          (1730003600, 40.0), (1730003660, 41.0)])

    def test_values_absolute(self):
        raw = [[1730000000, 21.5], [-60, 5.0]]
        self.assertEqual(_decode_timeseries(raw)[1][1], 5.0)  # не 5/100 и не 26.5

    def test_non_numeric_values(self):
        raw = [[1730000000, ["ch", "fl"]], [-60, []]]
        self.assertEqual(_decode_timeseries(raw),
                         [(1730000000, ["ch", "fl"]), (1730000060, [])])

    def test_empty(self):
        self.assertEqual(_decode_timeseries([]), [])


class TestThinPoints(unittest.TestCase):
    def test_shrinks_and_keeps_edges(self):
        pts = [(i * 60, i) for i in range(1442)]
        th = _thin_points(pts, 500)
        self.assertEqual(len(th), 500)
        self.assertEqual(th[0], pts[0])
        self.assertEqual(th[-1], pts[-1])

    def test_small_list_unchanged(self):
        pts = [(0, 1.0), (60, 2.0)]
        self.assertEqual(_thin_points(pts, 500), pts)

    def test_zero_means_no_limit(self):
        pts = [(i, i) for i in range(1000)]
        self.assertEqual(_thin_points(pts, 0), pts)


class TestRedact(unittest.TestCase):
    def _sample(self):
        return {"device": {"password": "p", "usbpassword": "u", "name": "n"},
                "wifi_settings": {"pass": "w", "netname": "net"},
                "users": [{"password": "up", "name": "user"}],
                "heating_circuits": [{"id": 1, "hysteresis": 1.0}]}

    def test_masks_all_secret_levels(self):
        r = _redact(self._sample())
        self.assertEqual(r["device"]["password"], "***")
        self.assertEqual(r["device"]["usbpassword"], "***")
        self.assertEqual(r["wifi_settings"]["pass"], "***")
        self.assertEqual(r["users"][0]["password"], "***")

    def test_keeps_non_secret_and_original(self):
        sample = self._sample()
        r = _redact(sample)
        self.assertEqual(r["device"]["name"], "n")
        self.assertEqual(r["heating_circuits"][0]["hysteresis"], 1.0)
        self.assertEqual(sample["device"]["password"], "p")  # оригинал цел

    def test_secret_field_set(self):
        self.assertEqual(SECRET_FIELDS, {"password", "pass", "usbpassword"})


class TestG2dkDecode(unittest.TestCase):
    """Кодировка температур режимов/кривых ПЗА: g2dk(t) = round(10t + 2730)."""

    def test_examples(self):
        for coded, temp in ((2945, 21.5), (2940, 21.0), (2930, 20.0),
                            (2730, 0.0), (2330, -40.0), (3430, 70.0)):
            self.assertEqual(round((coded - 2730) / 10, 1), temp)


if __name__ == "__main__":
    unittest.main()
