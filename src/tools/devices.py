"""
Инструменты группы «Устройства и состояние».
Группа 1: чтение данных устройств и текущего состояния системы.
"""

import json
from mcp.server.fastmcp import FastMCP
from zont_client import ZontClient, ZontAPIError


def register(mcp: FastMCP, client: ZontClient) -> None:

    @mcp.tool()
    def get_devices() -> str:
        """
        Получить список всех устройств ZONT в аккаунте.

        Возвращает полную конфигурацию: идентификаторы устройств, названия, тип,
        прошивку, часовой пояс, возможности (capabilities), отопительные контуры
        (z3k_config.heating_circuits), датчики (z3k_config.thermometers),
        охранные зоны (z3k_config.guard_zones) и пользовательские элементы управления.

        Используй этот инструмент первым при любом запросе, если device_id неизвестен.
        """
        try:
            data = client.get_devices(load_io=False)
            devices = data.get("devices", [])
            result = []
            for d in devices:
                result.append({
                    "id": d.get("id"),
                    "name": d.get("name"),
                    "device_type": d.get("device_type", {}).get("name"),
                    "is_active": d.get("is_active"),
                    "serial": d.get("serial"),
                    "firmware_version": d.get("firmware_version"),
                    "timezone_offset": d.get("timezone"),
                    "capabilities": d.get("capabilities", []),
                    "z3k_config_summary": {
                        "heating_circuits_count": len(
                            d.get("z3k_config", {}).get("heating_circuits", [])
                        ),
                        "thermometers_count": len(
                            d.get("z3k_config", {}).get("thermometers", [])
                        ),
                        "guard_zones_count": len(
                            d.get("z3k_config", {}).get("guard_zones", [])
                        ),
                    },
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

        Поле io['z3k-state'] содержит текущие показания всех объектов z3k_config.
        Поле io['last-boiler-state'] содержит детальное состояние котла по цифровой шине.
        """
        try:
            data = client.get_devices(load_io=True)
            devices = data.get("devices", [])
            device = next((d for d in devices if d.get("id") == device_id), None)
            if not device:
                return f"Устройство {device_id} не найдено."

            io = device.get("io", {})
            z3k_state = io.get("z3k-state", {})
            boiler_state = io.get("last-boiler-state", {})

            # Текущие температуры из z3k_state
            thermometers = device.get("z3k_config", {}).get("thermometers", [])
            temps = []
            for t in thermometers:
                tid = str(t.get("id"))
                sensor_state = z3k_state.get(tid, {})
                temps.append({
                    "id": t.get("id"),
                    "name": t.get("name"),
                    "curr_temp": sensor_state.get("curr_temp"),
                    "is_alarmed": sensor_state.get("is_alarmed"),
                })

            # Состояние отопительных контуров
            circuits = device.get("z3k_config", {}).get("heating_circuits", [])
            circuit_states = []
            for c in circuits:
                cid = str(c.get("id"))
                cs = z3k_state.get(cid, {})
                circuit_states.append({
                    "id": c.get("id"),
                    "name": c.get("name"),
                    "is_on": cs.get("is_on"),
                    "curr_temp": cs.get("curr_temp"),
                    "target_temp": cs.get("target_temp"),
                    "active_mode_id": cs.get("active_mode_id"),
                    "active_mode_name": cs.get("active_mode_name"),
                })

            adapters = device.get("z3k_config", {}).get("boiler_adapters", [])
            boiler_adapter_state = None
            if adapters:
                adapter = adapters[0]
                aid = str(adapter.get("id"))
                ast = z3k_state.get(aid, {})
                ot = ast.get("opentherm", {}) or {}
                boiler_adapter_state = {
                    "id": adapter.get("id"),
                    "name": adapter.get("name"),
                    "boiler_model": adapter.get("boiler_model"),
                    "bt": ot.get("bt"),
                    "cs": ot.get("cs"),
                    "rml": ot.get("rml"),
                    "ds": ot.get("ds"),
                    "rwt": ot.get("rwt"),
                    "ot": ot.get("ot"),
                    "dt": ot.get("dt"),
                    "wp": ot.get("wp"),
                    "s": ast.get("s"),
                }

            result = {
                "device_id": device_id,
                "device_name": device.get("name"),
                "is_active": device.get("is_active"),
                "signal_strength": io.get("signal_strength"),
                "power_voltage": io.get("power_voltage"),
                "thermometers": temps,
                "heating_circuits": circuit_states,
                "boiler_adapter": boiler_adapter_state,
                "boiler_state": boiler_state,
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

            z3k_config = device.get("z3k_config", {})
            io = device.get("io", {})
            z3k_state = io.get("z3k-state", {})
            circuits = z3k_config.get("heating_circuits", [])

            result = []
            for c in circuits:
                cid = str(c.get("id"))
                cs = z3k_state.get(cid, {})
                result.append({
                    "id": c.get("id"),
                    "name": c.get("name"),
                    "current_state": {
                        "is_on": cs.get("is_on"),
                        "curr_temp": cs.get("curr_temp"),
                        "target_temp": cs.get("target_temp"),
                        "active_mode_id": cs.get("active_mode_id"),
                        "active_mode_name": cs.get("active_mode_name"),
                    },
                    "available_modes": [
                        {
                            "id": m.get("id"),
                            "name": m.get("name"),
                            "target_temp": m.get("target_temp"),
                            "is_economy": m.get("is_economy"),
                        }
                        for m in c.get("modes", [])
                    ],
                    "temp_min": c.get("temp_min"),
                    "temp_max": c.get("temp_max"),
                    "temp_step": c.get("temp_step"),
                })
            return json.dumps(result, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def get_boiler_errors(device_id: int) -> str:
        """
        Получить текущие ошибки и аварийные состояния котла.
        Показывает код ошибки и её описание, если котёл передаёт данные по цифровой шине.

        Параметры:
            device_id: идентификатор устройства.
        """
        try:
            data = client.get_devices(load_io=True)
            devices = data.get("devices", [])
            device = next((d for d in devices if d.get("id") == device_id), None)
            if not device:
                return f"Устройство {device_id} не найдено."

            io = device.get("io", {})
            boiler_state = io.get("last-boiler-state", {})
            z3k_state = io.get("z3k-state", {})

            # Ошибки из boiler_state
            error_code = boiler_state.get("error_code")
            error_text = boiler_state.get("error_text")

            # Ошибки из z3k_state по контурам
            circuits = device.get("z3k_config", {}).get("heating_circuits", [])
            circuit_errors = []
            for c in circuits:
                cid = str(c.get("id"))
                cs = z3k_state.get(cid, {})
                if cs.get("boiler_error_code") or cs.get("is_alarmed"):
                    circuit_errors.append({
                        "circuit_id": c.get("id"),
                        "circuit_name": c.get("name"),
                        "error_code": cs.get("boiler_error_code"),
                        "error_text": cs.get("boiler_error_text"),
                        "is_alarmed": cs.get("is_alarmed"),
                    })

            result = {
                "device_id": device_id,
                "boiler_error_code": error_code,
                "boiler_error_text": error_text,
                "boiler_status": boiler_state.get("status"),
                "circuit_errors": circuit_errors,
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

            z3k_config = device.get("z3k_config", {})
            io = device.get("io", {})
            z3k_state = io.get("z3k-state", {})

            sensors = []

            # Термометры
            for t in z3k_config.get("thermometers", []):
                tid = str(t.get("id"))
                s = z3k_state.get(tid, {})
                sensors.append({
                    "type": "thermometer",
                    "id": t.get("id"),
                    "name": t.get("name"),
                    "curr_temp": s.get("curr_temp"),
                    "is_alarmed": s.get("is_alarmed"),
                    "rssi": s.get("rssi"),
                    "battery_voltage": s.get("battery_voltage"),
                })

            # Радиодатчики
            for r in z3k_config.get("radio_sensors", []):
                rid = str(r.get("id"))
                s = z3k_state.get(rid, {})
                sensors.append({
                    "type": "radio_sensor",
                    "id": r.get("id"),
                    "name": r.get("name"),
                    "value": s.get("value") or s.get("curr_temp"),
                    "rssi": s.get("rssi"),
                    "battery_voltage": s.get("battery_voltage"),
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
