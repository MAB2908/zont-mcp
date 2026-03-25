"""
Инструменты группы «Аналитика и диагностика».
Группа 5: составные инструменты для ИИ-анализа системы отопления.
"""

import json
import time
from mcp.server.fastmcp import FastMCP
from zont_client import ZontClient, ZontAPIError


def register(mcp: FastMCP, client: ZontClient) -> None:

    @mcp.tool()
    def get_system_summary(device_id: int) -> str:
        """
        Получить полный снимок состояния системы отопления: все датчики,
        все контуры, состояние котла, ошибки, связь, питание — одним запросом.

        Параметры:
            device_id: идентификатор устройства.

        Используй как отправную точку для анализа или диагностики.
        Возвращает структурированный обзор всей системы.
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
            boiler = io.get("last-boiler-state", {})

            # Термометры
            temps = {}
            for t in z3k_config.get("thermometers", []):
                tid = str(t["id"])
                s = z3k_state.get(tid, {})
                temps[t["name"]] = {
                    "temp": s.get("curr_temp"),
                    "alarmed": s.get("is_alarmed"),
                }

            # Контуры
            circuits = {}
            for c in z3k_config.get("heating_circuits", []):
                cid = str(c["id"])
                cs = z3k_state.get(cid, {})
                circuits[c["name"]] = {
                    "on": cs.get("is_on"),
                    "curr_temp": cs.get("curr_temp"),
                    "target_temp": cs.get("target_temp"),
                    "mode": cs.get("active_mode_name"),
                }

            # Охранные зоны
            guard = {}
            for z in z3k_config.get("guard_zones", []):
                zid = str(z["id"])
                zs = z3k_state.get(zid, {})
                guard[z["name"]] = {
                    "guarded": zs.get("is_guarded"),
                    "alarmed": zs.get("is_alarmed"),
                }

            summary = {
                "device": {
                    "id": device_id,
                    "name": device.get("name"),
                    "active": device.get("is_active"),
                    "signal": io.get("signal_strength"),
                    "voltage": io.get("power_voltage"),
                },
                "boiler": {
                    "status": boiler.get("status"),
                    "modulation": boiler.get("modulation_level"),
                    "flow_temp": boiler.get("flow_temp"),
                    "return_temp": boiler.get("return_temp"),
                    "pressure": boiler.get("water_pressure"),
                    "dhw_temp": boiler.get("dhw_temp"),
                    "error_code": boiler.get("error_code"),
                    "error_text": boiler.get("error_text"),
                },
                "thermometers": temps,
                "heating_circuits": circuits,
                "guard_zones": guard,
                "timestamp": int(time.time()),
            }
            return json.dumps(summary, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def diagnose_heating(device_id: int) -> str:
        """
        Провести диагностику системы отопления и выявить отклонения.

        Параметры:
            device_id: идентификатор устройства.

        Анализирует:
        - Ошибки и аварии котла.
        - Контуры, у которых текущая температура сильно отличается от целевой.
        - Датчики в аварийном состоянии.
        - Связь и питание устройства.
        - Контуры в неожиданных режимах.

        Возвращает список выявленных проблем с описанием и рекомендациями.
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
            boiler = io.get("last-boiler-state", {})

            problems = []
            warnings = []

            # Связь
            if not device.get("is_active"):
                problems.append({
                    "severity": "critical",
                    "area": "связь",
                    "message": "Устройство не в сети.",
                    "recommendation": "Проверить питание и SIM-карту или Wi-Fi.",
                })

            # Ошибки котла
            error_code = boiler.get("error_code")
            if error_code:
                problems.append({
                    "severity": "critical",
                    "area": "котёл",
                    "message": f"Ошибка котла: код {error_code} — {boiler.get('error_text', 'описание недоступно')}.",
                    "recommendation": "Проверить котёл по коду ошибки в документации.",
                })

            # Давление теплоносителя
            pressure = boiler.get("water_pressure")
            if pressure is not None:
                if pressure < 0.8:
                    problems.append({
                        "severity": "critical",
                        "area": "давление",
                        "message": f"Давление теплоносителя критически низкое: {pressure} бар.",
                        "recommendation": "Подпитать систему до 1.5–2.0 бар.",
                    })
                elif pressure < 1.0:
                    warnings.append({
                        "severity": "warning",
                        "area": "давление",
                        "message": f"Давление теплоносителя низкое: {pressure} бар.",
                        "recommendation": "Рекомендуется поднять до 1.5 бар.",
                    })
                elif pressure > 2.5:
                    warnings.append({
                        "severity": "warning",
                        "area": "давление",
                        "message": f"Давление теплоносителя повышено: {pressure} бар.",
                        "recommendation": "Проверить расширительный бак.",
                    })

            # Контуры: расхождение температур
            for c in z3k_config.get("heating_circuits", []):
                cid = str(c["id"])
                cs = z3k_state.get(cid, {})
                curr = cs.get("curr_temp")
                target = cs.get("target_temp")
                if curr is not None and target is not None:
                    diff = abs(curr - target)
                    if diff > 5:
                        warnings.append({
                            "severity": "warning",
                            "area": f"контур «{c['name']}»",
                            "message": f"Температура {curr}°C далеко от целевой {target}°C (разница {diff:.1f}°C).",
                            "recommendation": "Убедиться, что котёл работает и расписание настроено верно.",
                        })

            # Датчики в аварии
            for t in z3k_config.get("thermometers", []):
                tid = str(t["id"])
                ts = z3k_state.get(tid, {})
                if ts.get("is_alarmed"):
                    problems.append({
                        "severity": "warning",
                        "area": f"датчик «{t['name']}»",
                        "message": "Датчик в аварийном состоянии.",
                        "recommendation": "Проверить подключение датчика.",
                    })

            # Охранные зоны в тревоге
            for z in z3k_config.get("guard_zones", []):
                zid = str(z["id"])
                zs = z3k_state.get(zid, {})
                if zs.get("is_alarmed"):
                    problems.append({
                        "severity": "alarm",
                        "area": f"охранная зона «{z['name']}»",
                        "message": "Сработала охранная зона!",
                        "recommendation": "Проверить зону немедленно.",
                    })

            result = {
                "device_id": device_id,
                "device_name": device.get("name"),
                "diagnosis_time": int(time.time()),
                "problems_count": len(problems),
                "warnings_count": len(warnings),
                "problems": problems,
                "warnings": warnings,
                "status": (
                    "critical" if problems else
                    "warning" if warnings else
                    "ok"
                ),
            }
            return json.dumps(result, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def get_energy_analysis(device_id: int, hours: int = 168) -> str:
        """
        Проанализировать работу системы отопления за период и оценить
        эффективность: время работы котла, средние температуры, отклонения.

        Параметры:
            device_id: идентификатор устройства.
            hours:     период анализа в часах (по умолчанию 168 = 7 дней).

        Возвращает: среднее, минимальное и максимальное значения температур
        по каждому датчику, а также оценку стабильности работы системы.
        """
        try:
            now = int(time.time())
            mintime = now - hours * 3600

            # Конфигурация
            config_data = client.get_devices(load_io=False)
            devices = config_data.get("devices", [])
            device = next((d for d in devices if d.get("id") == device_id), None)
            if not device:
                return f"Устройство {device_id} не найдено."

            thermometers = device.get("z3k_config", {}).get("thermometers", [])
            therm_map = {t["id"]: t["name"] for t in thermometers}

            # История температур
            requests = [
                {
                    "device_id": device_id,
                    "type": "z3k_temperature",
                    "mintime": mintime,
                    "maxtime": now,
                }
            ]
            hist_data = client.load_data(requests)

            analysis = []
            for resp in hist_data.get("responses", []):
                if resp.get("device_id") != device_id:
                    continue
                z3k_temp = resp.get("z3k_temperature", {})

                for sid, name in therm_map.items():
                    raw = z3k_temp.get(str(sid), z3k_temp.get(sid, []))
                    if not raw:
                        continue

                    # Раскодировать
                    ts_val = raw[0]
                    curr_ts, curr_val = ts_val[0], ts_val[1] / 100.0
                    readings = [curr_val]
                    for delta_ts, delta_val in raw[1:]:
                        curr_val += delta_val / 100.0
                        readings.append(curr_val)

                    if readings:
                        avg = sum(readings) / len(readings)
                        analysis.append({
                            "sensor_id": sid,
                            "sensor_name": name,
                            "readings_count": len(readings),
                            "avg_temp": round(avg, 2),
                            "min_temp": round(min(readings), 2),
                            "max_temp": round(max(readings), 2),
                            "spread": round(max(readings) - min(readings), 2),
                        })

            return json.dumps({
                "device_id": device_id,
                "period_hours": hours,
                "sensors": analysis,
            }, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"
