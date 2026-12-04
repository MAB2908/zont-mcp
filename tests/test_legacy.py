"""
Тесты поддержки термостатов ZONT предыдущего поколения (H-1/H-1V, не z3k).

Фикстура повторяет структуру ответа devices для ZONT H-1V (проверено на живом
приборе 2026-12-04), но все значения, имена, серийные номера и идентификаторы
вымышлены. Запуск: python -m unittest discover tests
"""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tools.legacy import (
    flag_time_share,
    legacy_boiler,
    legacy_diagnose,
    legacy_history_analysis,
    legacy_modes,
    legacy_sensors,
    legacy_summary,
    platform_of,
)
from zont_client import (
    UnsupportedDeviceError,
    ZontClient,
    is_legacy_thermostat,
)

NOW = 1_800_000_000

LEGACY_DEVICE = {
    "id": 100001,
    "name": "Дача",
    "device_type": {"code": "T100", "name": "H-1"},
    "visible_device_type": "ZONT H-1V",
    "widget_type": "zth",
    "is_active": True,
    "online": True,
    "last_receive_time": NOW - 30,
    "capabilities": ["has_thermostat", "has_rf", "has_pza"],
    "firmware_version": [158, 154],
    "boiler_info": {"vendor": "Protherm", "model": ""},
    "ot_enabled": True,
    "ot_mode": "analog",
    "ot_boiler_type": "protherm",
    "ot_min_setpoint": 5.0,
    "ot_max_setpoint": 70.0,
    "ot_max_ml": 40.0,
    "ot_min_wp": 1.0,
    "thermostat_hysteresis": 0.2,
    "boiler_delay": {"on": 600, "off": 900},
    "pza": {"enabled": False, "curve": 15},
    "tempstep": 0.5,
    "thermostat_temps_limits": {"1": {"min": 15, "max": 32}},
    "thermostat_target_temps": {"1": {"manual": True, "temp": 22.0}},
    "thermostat_ext_mode": 0,
    "thermostat_ext_modes_config": {
        "0": {"active": True, "name": "Комфорт", "zone_temp": {"1": 22.0}},
        "1": {"active": True, "name": "Эконом", "zone_temp": {"1": 15.0}},
        "4": {"active": False, "name": ""},
    },
    "thermometers": [
        {"uuid": "u-radio", "serial": "%11111%", "type": "radio", "slot": 0,
         "name": "Спальня", "functions": [], "last_state": "malfunction",
         "last_value": None},
        {"uuid": "u-room", "serial": "AA01", "type": "wired", "slot": 1,
         "name": "Гостиная", "functions": [{"f": "control", "zone": 1}],
         "last_state": "ok", "last_value": 18.0},
        {"uuid": "u-ret", "serial": "AA02", "type": "wired", "slot": 2,
         "name": "Обратка", "functions": [{"f": "heat", "zone": 1}],
         "last_state": "ok", "last_value": 30.0},
    ],
    "rf_status": {
        "s_%11111%": {"bat_v": 2.1, "dbm": -70, "temp": 21.0,
                      "time": NOW - 10 * 86400},
    },
    "io": {
        "gsm-state": {"level": 20},
        "power-source": "main",
        "voltage": 12.3,
        "thermometers-state": {
            "u-room": {"last_state": "ok", "last_value": 18.5},
        },
        "last-boiler-state": {
            "time": NOW - 60,
            "power": True,
            "fail": False,
            "thermostat_mode": "idle",
            "target_temp": 22.0,
            "boiler_work_time": 60,
            "dhw_t": 25.0,
            "ot": {"s": ["ch", "fl"], "cs": 70.0, "rml": 50.0, "wp": 1.4,
                   "bt": 35.0, "rwt": 0.0},
        },
    },
}

Z3K_DEVICE = {"id": 200002, "z3k_config": {"heating_circuits": [{"id": 1}]},
              "capabilities": ["has_thermostat"]}


def _dev(**io_boiler):
    d = copy.deepcopy(LEGACY_DEVICE)
    d["io"]["last-boiler-state"].update(io_boiler)
    return d


class TestDetection(unittest.TestCase):
    def test_legacy_detected(self):
        self.assertTrue(is_legacy_thermostat(LEGACY_DEVICE))
        self.assertEqual(platform_of(LEGACY_DEVICE), "legacy_thermostat")

    def test_z3k_not_legacy(self):
        self.assertFalse(is_legacy_thermostat(Z3K_DEVICE))
        self.assertEqual(platform_of(Z3K_DEVICE), "z3k")

    def test_unknown(self):
        self.assertEqual(platform_of({"id": 1, "capabilities": ["has_gps"]}), "unknown")


class TestReaders(unittest.TestCase):
    def test_sensors(self):
        s = {x["id"]: x for x in legacy_sensors(LEGACY_DEVICE)}
        self.assertEqual(s["u-room"]["curr_temp"], 18.5)  # io приоритетнее
        self.assertEqual(s["u-room"]["function"], "control")
        self.assertTrue(s["u-room"]["sensor_ok"])
        self.assertEqual(s["u-radio"]["type"], "radio_sensor")
        self.assertFalse(s["u-radio"]["sensor_ok"])
        self.assertEqual(s["u-radio"]["battery_v"], 2.1)
        self.assertEqual(s["u-ret"]["function"], "heat")

    def test_modes(self):
        m = legacy_modes(LEGACY_DEVICE)
        self.assertEqual(m["current_mode_name"], "Комфорт")
        self.assertEqual([x["id"] for x in m["modes"]], [0, 1])  # неактивный скрыт
        self.assertEqual(m["hysteresis"], 0.2)
        self.assertEqual(m["boiler_delay_s"], {"on": 600, "off": 900})

    def test_boiler(self):
        b = legacy_boiler(LEGACY_DEVICE)
        self.assertEqual(b["flow_temp"], 35.0)
        self.assertEqual(b["modulation"], 50.0)
        self.assertEqual(b["pressure_bar"], 1.4)
        self.assertIsNone(b["return_temp"])  # 0.0 — котёл не передаёт
        self.assertIsNone(b["model"])
        self.assertIn("отопление", b["status_labels"])
        self.assertEqual(b["opentherm"]["max_setpoint"], 70.0)

    def test_summary_shape(self):
        s = legacy_summary(LEGACY_DEVICE)
        self.assertEqual(s["device"]["platform"], "legacy_thermostat")
        self.assertEqual(s["device"]["model"], "ZONT H-1V")
        self.assertEqual(len(s["sensors"]), 3)


class TestDiagnose(unittest.TestCase):
    def _areas(self, items):
        return [i["area"] for i in items]

    def test_baseline(self):
        problems, warnings = legacy_diagnose(LEGACY_DEVICE, now=NOW)
        self.assertEqual(problems, [])
        areas = self._areas(warnings)
        self.assertIn("датчик «Спальня»", areas)
        self.assertIn("регулирование", areas)  # непрерывная работа, 18.5 < 22
        radio = next(w for w in warnings if w["area"] == "датчик «Спальня»")
        self.assertIn("10 дн.", radio["message"])

    def test_fail_and_low_pressure(self):
        d = _dev(fail=True)
        d["io"]["last-boiler-state"]["ot"]["wp"] = 0.6
        problems, _ = legacy_diagnose(d, now=NOW)
        areas = self._areas(problems)
        self.assertIn("котёл", areas)
        self.assertIn("давление", areas)

    def test_stale_state(self):
        _, warnings = legacy_diagnose(_dev(time=NOW - 3 * 3600), now=NOW)
        self.assertTrue(any("не обновлялось" in w["message"] for w in warnings))

    def test_offline(self):
        d = copy.deepcopy(LEGACY_DEVICE)
        d["online"] = False
        problems, _ = legacy_diagnose(d, now=NOW)
        self.assertIn("связь", self._areas(problems))

    def test_no_continuous_warning_when_warm(self):
        d = copy.deepcopy(LEGACY_DEVICE)
        d["io"]["thermometers-state"]["u-room"]["last_value"] = 22.0
        _, warnings = legacy_diagnose(d, now=NOW)
        self.assertNotIn("регулирование", self._areas(warnings))


class TestHistory(unittest.TestCase):
    def test_flag_time_share(self):
        pts = [(0, ["ch", "fl"]), (60, ["ch"]), (90, None)]
        # fl 0–60, нет fl 60–90, нет данных 90–120
        self.assertEqual(flag_time_share(pts, "fl", 0, 120), round(60 / 90, 3))
        self.assertEqual(flag_time_share(pts, "ch", 0, 120), 1.0)
        self.assertIsNone(flag_time_share([], "fl", 0, 120))

    def test_analysis(self):
        tw = {
            "boiler_work_time": [[1000, 30], [-60, 60]],
            "ot": {
                "bt": [[1000, 30.0], [-60, 40.0]],
                "rwt": [[1000, 0.0], [-60, 0.0]],
                "s": [[1000, ["ch", "fl"]]],
            },
        }
        temp = {"u-room": {"name": "Гостиная", "temperature": [[1000, 20.0], [-60, 21.0]]}}
        a = legacy_history_analysis(tw, temp, 1000, 1120)
        self.assertEqual(a["boiler"]["bt"]["avg"], 35.0)
        self.assertNotIn("rwt", a["boiler"])  # одни нули — котёл не передаёт
        self.assertEqual(a["heating_share"], 1.0)
        self.assertEqual(a["work_time"]["max"], 60)
        self.assertEqual(a["sensors"][0]["sensor_name"], "Гостиная")


class TestWriteGuard(unittest.TestCase):
    def _client(self, device):
        c = ZontClient(client_email="test@example.com", token="x")
        c.get_devices = lambda load_io=True: {"devices": [device]}

        def _no_network(*a, **kw):
            raise AssertionError("запрос не должен уходить в сеть")
        c._post = _no_network
        c._post_lk = _no_network
        return c

    def test_z3k_command_blocked_on_legacy(self):
        c = self._client(LEGACY_DEVICE)
        with self.assertRaises(UnsupportedDeviceError):
            c.send_z3k_command(100001, "SelectHeatingMode", 1, {"state": 1})

    def test_z3k_config_blocked_on_legacy(self):
        c = self._client(LEGACY_DEVICE)
        with self.assertRaises(UnsupportedDeviceError):
            c.save_z3k_config(100001, {"device": {}})

    def test_z3k_device_passes_guard(self):
        c = self._client(Z3K_DEVICE)
        c._post = lambda *a, **kw: {"ok": True}
        self.assertEqual(c.send_z3k_command(200002, "RunScenario")["ok"], True)


if __name__ == "__main__":
    unittest.main()
