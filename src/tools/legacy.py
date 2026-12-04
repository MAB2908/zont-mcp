"""
Поддержка термостатов ZONT предыдущего поколения (не z3k).

Приборы вроде ZONT H-1 / H-1V / H-2 (device_type T100 и подобные, widget_type
"zth") не имеют раздела z3k_config: их настройки и состояние лежат прямо
в полях устройства. Формат проверен по живому ZONT H-1V (прошивка 158/154)
с котлом Protherm по OpenTherm, 2026-12-04:

    thermometers                — список датчиков: uuid, serial, type
                                  (wired/radio), name, functions
                                  ([{"f": "control"|"heat", "zone": 1}]),
                                  last_state ("ok"|"malfunction"), last_value
    rf_status["s_<serial>"]     — радиодатчик: temp, bat_v, dbm, time
    thermostat_ext_modes_config — режимы {"0": {name, active, zone_temp, ...}}
    thermostat_ext_mode         — индекс текущего режима
    thermostat_hysteresis, boiler_delay {on, off} (с), pza {enabled, curve},
    ot_enabled, ot_mode, ot_min_setpoint, ot_max_setpoint, ot_max_ml, boiler_info
    io["last-boiler-state"]     — {time, power, fail, thermostat_mode, gate,
                                  target_temp, boiler_work_time, dhw_t,
                                  zones: {"1": {target_temp, worktime}},
                                  ot: {s, cs, rml, wp, bt, rwt}}

История: load_data с data_types "temperature" (датчики по uuid, серия
"temperature") и "thermostat_work" (те же ключи, что в last-boiler-state,
ot — словарь именованных серий). Тип z3k_* для этих приборов не работает.

Команды z3k (send_z3k_command) и запись z3k-конфига (save_z3k_config)
к этим приборам не применимы — ZontClient._require_z3k их блокирует.
"""

from __future__ import annotations

import time
from typing import Any

from zont_client import is_legacy_thermostat

# Ключи телеметрии OpenTherm в last-boiler-state.ot / thermostat_work.ot
OT_LABELS = {
    "bt": "температура подачи (°C)",
    "cs": "уставка подачи от термостата (°C)",
    "rml": "модуляция (%)",
    "wp": "давление теплоносителя (бар)",
    "rwt": "температура обратки по OpenTherm (°C; 0 — котёл не передаёт)",
    "dt": "температура ГВС (°C)",
    "fr": "расход ГВС (л/мин)",
    "ot": "уличная температура по OpenTherm (°C)",
    "s": "флаги статуса (ch — отопление, dhw — ГВС, fl — нагрев/пламя)",
}

STATUS_FLAG_LABELS = {
    "ch": "отопление",
    "dhw": "ГВС",
    "fl": "нагрев (пламя/ТЭНы)",
    "fault": "авария",
}

# Состояние last-boiler-state старше этого считается устаревшим
STALE_STATE_SECONDS = 30 * 60


def platform_of(device: dict) -> str:
    """Платформа прибора: z3k, legacy_thermostat или unknown."""
    if device.get("z3k_config"):
        return "z3k"
    if is_legacy_thermostat(device):
        return "legacy_thermostat"
    return "unknown"


def _boiler_state(device: dict) -> dict:
    return (device.get("io") or {}).get("last-boiler-state") or {}


def _sensor_function(t: dict) -> str | None:
    funcs = t.get("functions") or []
    if funcs:
        return funcs[0].get("f")
    return t.get("function")


def legacy_sensors(device: dict) -> list[dict]:
    """Датчики температуры с текущими значениями (проводные и радио)."""
    io_states = (device.get("io") or {}).get("thermometers-state") or {}
    rf = device.get("rf_status") or {}
    result = []
    for t in device.get("thermometers") or []:
        state = {**t, **(io_states.get(t.get("uuid")) or {})}
        item: dict[str, Any] = {
            "type": "radio_sensor" if t.get("type") == "radio" else "wired_temperature_sensor",
            "id": t.get("uuid"),
            "slot": t.get("slot"),
            "name": t.get("name"),
            "function": _sensor_function(t),
            "curr_temp": state.get("last_value"),
            "state": state.get("last_state"),
            "sensor_ok": state.get("last_state") == "ok",
            "value_time": state.get("last_value_time"),
        }
        if t.get("type") == "radio":
            r = rf.get(f"s_{t.get('serial')}") or {}
            item.update({
                "battery_v": r.get("bat_v"),
                "rssi_dbm": r.get("dbm"),
                "last_radio_time": r.get("time"),
            })
        result.append(item)
    return result


def legacy_modes(device: dict) -> dict:
    """Режимы термостата, текущий режим и параметры регулирования."""
    cfg = device.get("thermostat_ext_modes_config") or {}
    current = device.get("thermostat_ext_mode")
    modes = []
    for key in sorted(cfg, key=lambda k: int(k) if str(k).isdigit() else 0):
        m = cfg[key] or {}
        if not m.get("active"):
            continue
        modes.append({
            "id": int(key) if str(key).isdigit() else key,
            "name": m.get("name"),
            "zone_temps": m.get("zone_temp") or {},
            "schedule_number": m.get("schedule_number"),
            "is_current": str(key) == str(current),
        })
    current_name = next((m["name"] for m in modes if m["is_current"]), None)
    return {
        "current_mode_id": current,
        "current_mode_name": current_name,
        "modes": modes,
        "target_temps": device.get("thermostat_target_temps"),
        "temp_limits": device.get("thermostat_temps_limits"),
        "temp_step": device.get("tempstep"),
        "hysteresis": device.get("thermostat_hysteresis"),
        "boiler_delay_s": device.get("boiler_delay"),
        "weather_compensation": device.get("pza"),
    }


def legacy_boiler(device: dict) -> dict:
    """Состояние котла: телеметрия OpenTherm, флаги и настройки связи."""
    st = _boiler_state(device)
    ot = st.get("ot") or {}
    info = device.get("boiler_info") or {}
    flags = ot.get("s") or []
    return {
        "vendor": info.get("vendor") or device.get("ot_boiler_type"),
        "model": info.get("model") or None,
        "state_time": st.get("time"),
        "power": st.get("power"),
        "fail": st.get("fail"),
        "thermostat_mode": st.get("thermostat_mode"),
        "target_temp": st.get("target_temp"),
        "work_time": st.get("boiler_work_time"),
        "flow_temp": ot.get("bt"),
        "return_temp": ot.get("rwt") if ot.get("rwt") else None,
        "setpoint": ot.get("cs"),
        "modulation": ot.get("rml"),
        "pressure_bar": ot.get("wp"),
        "status_flags": flags,
        "status_labels": [STATUS_FLAG_LABELS.get(f, f) for f in flags],
        "dhw_setpoint": st.get("dhw_t"),
        "opentherm": {
            "enabled": device.get("ot_enabled"),
            "mode": device.get("ot_mode"),
            "min_setpoint": device.get("ot_min_setpoint"),
            "max_setpoint": device.get("ot_max_setpoint"),
            "max_modulation": device.get("ot_max_ml"),
            "min_pressure": device.get("ot_min_wp"),
        },
    }


def legacy_connection(device: dict) -> dict:
    io = device.get("io") or {}
    return {
        "online": device.get("online"),
        "last_receive_time": device.get("last_receive_time"),
        "gsm_level": (io.get("gsm-state") or {}).get("level"),
        "power_source": io.get("power-source"),
        "voltage": io.get("voltage"),
    }


def legacy_summary(device: dict) -> dict:
    """Полный снимок для get_system_summary / get_device_state."""
    sensors = legacy_sensors(device)
    return {
        "device": {
            "id": device.get("id"),
            "name": device.get("name"),
            "model": device.get("visible_device_type"),
            "platform": "legacy_thermostat",
            "active": device.get("is_active"),
            "firmware_version": device.get("firmware_version"),
            **legacy_connection(device),
        },
        "boiler": legacy_boiler(device),
        "thermostat": legacy_modes(device),
        "sensors": sensors,
        "timestamp": int(time.time()),
    }


def legacy_diagnose(device: dict, now: int | None = None) -> tuple[list[dict], list[dict]]:
    """Проблемы и предупреждения для legacy-термостата."""
    now = int(time.time()) if now is None else now
    problems: list[dict] = []
    warnings: list[dict] = []

    def add(target, severity, area, message, recommendation):
        target.append({"severity": severity, "area": area,
                       "message": message, "recommendation": recommendation})

    conn = legacy_connection(device)
    if not device.get("is_active") or conn["online"] is False:
        add(problems, "critical", "связь", "Устройство не в сети.",
            "Проверить питание прибора и SIM-карту.")
    if conn["power_source"] and conn["power_source"] != "main":
        add(warnings, "warning", "питание",
            f"Прибор работает от резервного источника ({conn['power_source']}).",
            "Проверить сетевое питание.")

    boiler = legacy_boiler(device)
    st_time = boiler["state_time"]
    if st_time and now - st_time > STALE_STATE_SECONDS:
        add(warnings, "warning", "котёл",
            f"Состояние котла не обновлялось {(now - st_time) // 60} мин.",
            "Проверить связь прибора с сервером и котлом.")
    if boiler["fail"]:
        add(problems, "critical", "котёл", "Котёл сообщает об аварии (fail).",
            "Посмотреть код ошибки на панели котла и в журнале событий (get_events).")
    if boiler["power"] is False:
        add(warnings, "warning", "котёл", "Котёл сообщает: питание выключено (power=false).",
            "Проверить питание котла.")
    if device.get("ot_enabled") and not (_boiler_state(device).get("ot")):
        add(warnings, "warning", "котёл",
            "OpenTherm включён, но телеметрия от котла не приходит.",
            "Проверить подключение шины OpenTherm к котлу.")

    pressure = boiler["pressure_bar"]
    if isinstance(pressure, (int, float)) and pressure > 0:
        min_wp = device.get("ot_min_wp") or 0.8
        if pressure < min_wp:
            add(problems, "critical", "давление",
                f"Давление теплоносителя низкое: {pressure:.2f} бар.",
                "Подпитать систему до 1.3–2.0 бар и проверить на протечки.")
        elif pressure > 2.5:
            add(warnings, "warning", "давление",
                f"Давление теплоносителя повышено: {pressure:.2f} бар.",
                "Проверить расширительный бак и подпиточный кран.")

    control_temp = None
    for s in legacy_sensors(device):
        if not s["sensor_ok"]:
            extra = ""
            if s["type"] == "radio_sensor" and s.get("last_radio_time"):
                days = (now - s["last_radio_time"]) // 86400
                extra = f" Последний радиосигнал {days} дн. назад."
            add(warnings, "warning", f"датчик «{s['name']}»",
                f"Датчик неисправен или не отвечает (состояние {s['state']}).{extra}",
                "Заменить батарею/проверить датчик или удалить его из настроек.")
        if s["function"] == "control" and s["sensor_ok"]:
            control_temp = s["curr_temp"]

    target = boiler["target_temp"]
    if control_temp is not None and target is not None:
        diff = target - control_temp
        if abs(diff) > 5:
            add(warnings, "warning", "регулирование",
                f"Температура регулирующего датчика {control_temp}°C далеко от целевой "
                f"{target}°C (разница {diff:+.1f}°C).",
                "Проверить мощность котла, уставки и расположение датчика.")
        work = boiler["work_time"]
        if diff > 1 and isinstance(work, (int, float)) and work >= 55:
            add(warnings, "warning", "регулирование",
                f"Котёл работает почти непрерывно (work_time={work}), но температура "
                f"{control_temp}°C ниже целевой {target}°C.",
                "Возможна нехватка мощности или ограничение уставки/модуляции. "
                "Проанализировать get_boiler_history и get_energy_analysis.")

    return problems, warnings


def summarize_series(points: list[tuple[int, Any]]) -> dict | None:
    """Мин/макс/среднее по числовому ряду (None, если чисел нет)."""
    vals = [v for _, v in points if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not vals:
        return None
    return {
        "count": len(vals),
        "avg": round(sum(vals) / len(vals), 2),
        "min": round(min(vals), 2),
        "max": round(max(vals), 2),
    }


def flag_time_share(points: list[tuple[int, Any]], flag: str, start: int, end: int) -> float | None:
    """Доля времени [start, end], когда в ряду флагов присутствовал flag.

    Ряд флагов разреженный (точка при изменении), значение действует до
    следующей точки. None-значения (нет данных) исключаются из знаменателя.
    """
    if not points or end <= start:
        return None
    on = known = 0
    pts = sorted(points, key=lambda p: p[0])
    for i, (ts, val) in enumerate(pts):
        seg_start = max(ts, start)
        seg_end = min(pts[i + 1][0] if i + 1 < len(pts) else end, end)
        if seg_end <= seg_start or val is None:
            continue
        dur = seg_end - seg_start
        known += dur
        if flag in (val or []):
            on += dur
    return round(on / known, 3) if known else None


def legacy_history_analysis(thermostat_work: dict, temperature: dict,
                            start: int, end: int) -> dict:
    """Сводка истории thermostat_work + temperature для get_energy_analysis."""
    from tools.history import _decode_timeseries

    ot = (thermostat_work or {}).get("ot") or {}
    boiler: dict[str, Any] = {}
    for key in ("bt", "cs", "rml", "wp", "rwt"):
        stats = summarize_series(_decode_timeseries(ot.get(key) or []))
        if stats and not (key == "rwt" and stats["max"] == 0):
            boiler[key] = {"label": OT_LABELS[key], **stats}
    flags = _decode_timeseries(ot.get("s") or [])
    work = summarize_series(_decode_timeseries(thermostat_work.get("boiler_work_time") or []))
    sensors = []
    for uuid, item in (temperature or {}).items():
        stats = summarize_series(_decode_timeseries(item.get("temperature") or []))
        if stats:
            sensors.append({"sensor_id": uuid, "sensor_name": item.get("name"), **stats})
    return {
        "boiler": boiler,
        "heating_share": flag_time_share(flags, "fl", start, end),
        "ch_share": flag_time_share(flags, "ch", start, end),
        "work_time": work,
        "sensors": sensors,
    }
