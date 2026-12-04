"""
Инструменты группы «Устройства и состояние».
Группа 1: чтение данных устройств и текущего состояния системы.
"""

import json

from mcp.server.fastmcp import FastMCP

from tools.legacy import (
    is_legacy_thermostat,
    legacy_boiler,
    legacy_modes,
    legacy_sensors,
    legacy_summary,
    platform_of,
)
from zont_client import ZontAPIError, ZontClient


def _extract_boiler(device: dict) -> dict:
    """Текущее состояние котла из z3k-state по идентификатору адаптера шины.

    Формат (проверен по живому состоянию 2026-11-05):
    z3k-state[<adapter_id>] = {
      "ot": {"s": [флаги], "cs": уставка подачи, "rml": модуляция %,
             "bt": температура теплоносителя, "ds": уставка ГВС},
      "status": {"boiler_fail", "no_boiler_connection",
                 "no_adapter_connection", ...} — аварийные флаги,
      "mode": {...}, "flags": {...}}
    Поле io['last-boiler-state'] бывает null даже при живом адаптере —
    полагаться на него нельзя.
    """
    cfg = device.get("z3k_config", {})
    state = device.get("io", {}).get("z3k-state", {})
    for adapter in cfg.get("boiler_adapters", []) or []:
        obj = state.get(str(adapter.get("id")))
        if isinstance(obj, dict):
            return {
                "adapter_id": adapter.get("id"),
                "adapter_name": adapter.get("name"),
                "boiler_model": adapter.get("boiler_model"),
                **obj,
            }
    return {}


def register(mcp: FastMCP, client: ZontClient) -> None:

    @mcp.tool()
    def get_devices() -> str:
        """
        Получить список всех устройств ZONT в аккаунте (сводку по каждому).

        Возвращает идентификаторы, названия, тип, прошивку, часовой пояс,
        возможности (capabilities) и краткую сводку конфигурации (количество
        контуров, датчиков, охранных зон). Полная конфигурация устройства —
        инструментом get_config.

        Используй этот инструмент первым при любом запросе, если device_id неизвестен.
        """
        try:
            data = client.get_devices(load_io=False)
            devices = data.get("devices", [])
            result = []
            for d in devices:
                cfg = d.get("z3k_config", {})
                result.append({
                    "id": d.get("id"),
                    "name": d.get("name"),
                    "device_type": d.get("device_type", {}).get("name"),
                    "model": d.get("visible_device_type"),
                    "platform": platform_of(d),
                    "is_active": d.get("is_active"),
                    "serial": d.get("serial"),
                    "firmware_version": d.get("firmware_version"),
                    "timezone_offset": d.get("timezone"),
                    "capabilities": d.get("capabilities", []),
                    "z3k_config_summary": {
                        "heating_circuits_count": len(cfg.get("heating_circuits", [])),
                        "wired_temperature_sensors_count": len(
                            cfg.get("wired_temperature_sensors", [])
                        ),
                        "radiosensors_count": len(cfg.get("radiosensors", [])),
                        "guard_zones_count": len(cfg.get("guard_zones", [])),
                    } if cfg else None,
                })
            return json.dumps(result, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def get_device_state(device_id: int) -> str:
        """
        Получить текущее состояние устройства: температуры датчиков, состояние котла,
        давление теплоносителя, уровень сигнала, напряжение питания, ошибки котла.

        Параметры:
            device_id: идентификатор устройства (из get_devices).

        Поле io['z3k-state'] содержит текущие показания всех объектов z3k_config
        (ключ — идентификатор объекта: датчик, контур, адаптер котла, реле).
        Состояние котла берётся из z3k-state по идентификатору адаптера шины.
        """
        try:
            data = client.get_devices(load_io=True)
            devices = data.get("devices", [])
            device = next((d for d in devices if d.get("id") == device_id), None)
            if not device:
                return f"Устройство {device_id} не найдено."
            if is_legacy_thermostat(device):
                return json.dumps(legacy_summary(device), ensure_ascii=False, indent=2)

            io = device.get("io", {})
            z3k_state = io.get("z3k-state", {})
            z3k_config = device.get("z3k_config", {})

            # Текущие температуры из z3k_state.
            # Проводные датчики — раздел wired_temperature_sensors
            # (имя «thermometers» в z3k-конфигурации не существует).
            sensors = z3k_config.get("wired_temperature_sensors", [])
            temps = []
            for t in sensors:
                tid = str(t.get("id"))
                sensor_state = z3k_state.get(tid, {})
                temps.append({
                    "id": t.get("id"),
                    "name": t.get("name"),
                    "curr_temp": sensor_state.get("curr_temp"),
                    "is_alarmed": sensor_state.get("is_alarmed"),
                })

            # Состояние отопительных контуров.
            # Активный режим — поле mode_id (active_mode_id в состоянии нет);
            # название берём из heating_modes.
            mode_names = {m.get("id"): m.get("name")
                          for m in z3k_config.get("heating_modes", [])}
            circuits = z3k_config.get("heating_circuits", [])
            circuit_states = []
            for c in circuits:
                cid = str(c.get("id"))
                cs = z3k_state.get(cid, {})
                circuit_states.append({
                    "id": c.get("id"),
                    "name": c.get("name"),
                    "target_temp": cs.get("target_temp"),
                    "setpoint_temp": cs.get("setpoint_temp"),
                    "active_mode_id": cs.get("mode_id"),
                    "active_mode_name": mode_names.get(cs.get("mode_id")),
                    "target_sensor_id": cs.get("target_sensor_id"),
                    "heating_mode_time_left": cs.get("heating_mode_time_left"),
                })

            # Связь и питание (проверенные ключи io, 2026-11-05)
            connection = {
                "connected_to_server": io.get("connection-state", {}).get("connected_to_server"),
                "channel": io.get("connection-state", {}).get("connection_channel"),
                "wifi_rssi": io.get("wifi-state", {}).get("rssi"),
                "gsm_level": io.get("gsm-state", {}).get("level"),
                "power_source": io.get("power-source"),
                "voltage": io.get("voltage"),
            }

            result = {
                "device_id": device_id,
                "device_name": device.get("name"),
                "is_active": device.get("is_active"),
                "connection": connection,
                "wired_temperature_sensors": temps,
                "heating_circuits": circuit_states,
                "boiler_state": _extract_boiler(device),
            }
            return json.dumps(result, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def get_heating_circuits(device_id: int) -> str:
        """
        Получить подробную информацию об отопительных контурах устройства:
        идентификаторы, названия, доступные режимы отопления с температурами,
        текущий активный режим, текущую и целевую температуру, статус работы.

        Параметры:
            device_id: идентификатор устройства.

        Используй этот инструмент перед командами управления, чтобы знать
        доступные режимы (их id) и текущее состояние контура.
        """
        try:
            data = client.get_devices(load_io=True)
            devices = data.get("devices", [])
            device = next((d for d in devices if d.get("id") == device_id), None)
            if not device:
                return f"Устройство {device_id} не найдено."
            if is_legacy_thermostat(device):
                return json.dumps({
                    "device_id": device_id,
                    "platform": "legacy_thermostat",
                    "note": "Термостат предыдущего поколения: один контур, режимы "
                            "термостата вместо z3k-контуров. Команды z3k к нему не применимы.",
                    "thermostat": legacy_modes(device),
                }, ensure_ascii=False, indent=2)

            z3k_config = device.get("z3k_config", {})
            io = device.get("io", {})
            z3k_state = io.get("z3k-state", {})
            circuits = z3k_config.get("heating_circuits", [])
            modes_all = z3k_config.get("heating_modes", [])
            timetable_ids = {
                t.get("id") for t in z3k_config.get("interval_timetables", [])
            }

            def _decode_tset(v):
                """Декодировать temperature_setting зоны режима (кодировка g2dk).

                g2dk(t) = round(10×t + 2730); пример: 2945 → 21.5 °C.
                Особые значения: 0 — режим «выключен», идентификатор
                расписания (interval_timetables) — температура по расписанию.
                """
                if v == 0:
                    return "выключен"
                if v in timetable_ids:
                    return "по расписанию"
                return round((v - 2730) / 10, 1)

            result = []
            mode_names = {m.get("id"): m.get("name") for m in modes_all}
            for c in circuits:
                cid = str(c.get("id"))
                cs = z3k_state.get(cid, {})
                # Режимы для контура ищем в heating_modes по зонам
                # (в объекте контура списка режимов нет).
                available_modes = []
                for m in modes_all:
                    zone = next(
                        (z for z in m.get("heating_zones", [])
                         if z.get("heating_circuit") == c.get("id")),
                        None,
                    )
                    if zone is None:
                        continue
                    available_modes.append({
                        "id": m.get("id"),
                        "name": m.get("name"),
                        "target_temp": _decode_tset(zone.get("temperature_setting")),
                        "pza": bool(zone.get("pza")),
                    })
                result.append({
                    "id": c.get("id"),
                    "name": c.get("name"),
                    "current_state": {
                        "target_temp": cs.get("target_temp"),
                        "setpoint_temp": cs.get("setpoint_temp"),
                        "active_mode_id": cs.get("mode_id"),
                        "active_mode_name": mode_names.get(cs.get("mode_id")),
                        "target_sensor_id": cs.get("target_sensor_id"),
                    },
                    "available_modes": available_modes,
                    "water_min_temperature": c.get("water_min_temperature"),
                    "water_max_temperature": c.get("water_max_temperature"),
                    "temp_step": z3k_config.get("temp_step"),
                })
            return json.dumps(result, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def get_boiler_errors(device_id: int) -> str:
        """
        Получить текущие аварийные состояния котла и адаптера цифровой шины.

        Параметры:
            device_id: идентификатор устройства.

        Аварии определяются по флагам статуса адаптера (z3k-state):
        boiler_fail — авария котла, no_boiler_connection — нет связи
        с котлом по шине, no_adapter_connection — нет связи с адаптером,
        event_connection_lost / event_boiler_fail — зафиксированные события.
        Дополнительно возвращается текущая телеметрия (bt, cs, rml, ds, s).
        """
        try:
            data = client.get_devices(load_io=True)
            devices = data.get("devices", [])
            device = next((d for d in devices if d.get("id") == device_id), None)
            if not device:
                return f"Устройство {device_id} не найдено."
            if is_legacy_thermostat(device):
                lb = legacy_boiler(device)
                faults = []
                if lb["fail"]:
                    faults.append("fail")
                if lb["power"] is False:
                    faults.append("no_power")
                return json.dumps({
                    "device_id": device_id,
                    "platform": "legacy_thermostat",
                    "faults_active": faults,
                    "has_faults": bool(faults),
                    "boiler": lb,
                }, ensure_ascii=False, indent=2)

            boiler = _extract_boiler(device)
            if not boiler:
                return json.dumps({
                    "device_id": device_id,
                    "adapter_found": False,
                    "message": "Адаптер цифровой шины не найден в конфигурации.",
                }, ensure_ascii=False, indent=2)

            status = boiler.get("status", {}) or {}
            active_faults = sorted(k for k, v in status.items() if v)
            result = {
                "device_id": device_id,
                "adapter_id": boiler.get("adapter_id"),
                "boiler_model": boiler.get("boiler_model"),
                "faults_active": active_faults,
                "has_faults": bool(active_faults),
                "status_flags": status,
                "telemetry": boiler.get("ot", {}),
            }
            return json.dumps(result, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def get_sensors(device_id: int) -> str:
        """
        Получить список всех датчиков устройства с текущими показаниями:
        проводные датчики температуры (1-wire, NTC), беспроводные радиодатчики,
        датчики давления, аналоговые входы.

        Параметры:
            device_id: идентификатор устройства.
        """
        try:
            data = client.get_devices(load_io=True)
            devices = data.get("devices", [])
            device = next((d for d in devices if d.get("id") == device_id), None)
            if not device:
                return f"Устройство {device_id} не найдено."
            if is_legacy_thermostat(device):
                return json.dumps(legacy_sensors(device), ensure_ascii=False, indent=2)

            z3k_config = device.get("z3k_config", {})
            io = device.get("io", {})
            z3k_state = io.get("z3k-state", {})

            sensors = []

            # Проводные датчики температуры (1-wire)
            for t in z3k_config.get("wired_temperature_sensors", []):
                tid = str(t.get("id"))
                s = z3k_state.get(tid, {})
                sensors.append({
                    "type": "wired_temperature_sensor",
                    "id": t.get("id"),
                    "name": t.get("name"),
                    "curr_temp": s.get("curr_temp"),
                    "is_alarmed": s.get("is_alarmed"),
                })

            # Аналоговые датчики температуры (NTC — терморезистор)
            for t in z3k_config.get("analog_temperature_sensors", []):
                tid = str(t.get("id"))
                s = z3k_state.get(tid, {})
                sensors.append({
                    "type": "analog_temperature_sensor",
                    "id": t.get("id"),
                    "name": t.get("name"),
                    "curr_temp": s.get("curr_temp"),
                    "is_alarmed": s.get("is_alarmed"),
                })

            # Радиодатчики — раздел radiosensors.
            # Ключи z3k-state радиодатчика отличаются от проводных:
            # temperature (не curr_temp) и battery (не battery_voltage)
            # (проверено по живому состоянию 2026-11-05).
            for r in z3k_config.get("radiosensors", []):
                rid = str(r.get("id"))
                s = z3k_state.get(rid, {})
                sensors.append({
                    "type": "radio_sensor",
                    "id": r.get("id"),
                    "name": r.get("name"),
                    "curr_temp": s.get("temperature"),
                    "humidity": s.get("humidity"),
                    "rssi": s.get("rssi"),
                    "battery": s.get("battery"),
                    "sensor_ok": s.get("sensor_ok"),
                    "is_alarmed": s.get("is_alarmed"),
                })

            # Аналоговые входы (давление и др.)
            for a in z3k_config.get("analog_inputs", []):
                aid = str(a.get("id"))
                s = z3k_state.get(aid, {})
                sensors.append({
                    "type": "analog_input",
                    "id": a.get("id"),
                    "name": a.get("name"),
                    "value": s.get("value"),
                    "unit": a.get("unit"),
                })

            return json.dumps(sensors, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"
