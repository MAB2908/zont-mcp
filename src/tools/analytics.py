"""
Инструменты группы «Аналитика и диагностика».
Группа 5: составные инструменты для ИИ-анализа системы отопления.
"""

import json
import time

from mcp.server.fastmcp import FastMCP

from tools.devices import _extract_boiler
from tools.history import _decode_timeseries
from tools.legacy import (
    is_legacy_thermostat,
    legacy_diagnose,
    legacy_history_analysis,
    legacy_summary,
)
from zont_client import ZontAPIError, ZontClient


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
            if is_legacy_thermostat(device):
                return json.dumps(legacy_summary(device), ensure_ascii=False, indent=2)

            z3k_config = device.get("z3k_config", {})
            io = device.get("io", {})
            z3k_state = io.get("z3k-state", {})

            mode_names = {m.get("id"): m.get("name")
                          for m in z3k_config.get("heating_modes", [])}

            # Проводные датчики температуры
            temps = {}
            for t in z3k_config.get("wired_temperature_sensors", []):
                tid = str(t["id"])
                s = z3k_state.get(tid, {})
                temps[t["name"]] = {
                    "temp": s.get("curr_temp"),
                    "alarmed": s.get("is_alarmed"),
                }

            # Радиодатчики (ключ состояния — temperature, есть sensor_ok)
            radios = {}
            for r in z3k_config.get("radiosensors", []):
                rid = str(r["id"])
                s = z3k_state.get(rid, {})
                radios[r["name"]] = {
                    "temp": s.get("temperature"),
                    "humidity": s.get("humidity"),
                    "battery": s.get("battery"),
                    "sensor_ok": s.get("sensor_ok"),
                }

            # Контуры (активный режим — mode_id, регулируемый датчик — target_sensor_id)
            circuits = {}
            for c in z3k_config.get("heating_circuits", []):
                cid = str(c["id"])
                cs = z3k_state.get(cid, {})
                sensor_id = cs.get("target_sensor_id")
                sensor_state = z3k_state.get(str(sensor_id), {}) if sensor_id else {}
                circuits[c["name"]] = {
                    "target_temp": cs.get("target_temp"),
                    "setpoint_temp": cs.get("setpoint_temp"),
                    "mode": mode_names.get(cs.get("mode_id")),
                    "sensor_temp": sensor_state.get("curr_temp",
                                                    sensor_state.get("temperature")),
                    "time_left_min": cs.get("heating_mode_time_left"),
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

            # Котёл: телеметрия ot и аварийные флаги адаптера шины
            boiler_raw = _extract_boiler(device)
            ot = boiler_raw.get("ot", {}) or {}
            boiler = {
                "model": boiler_raw.get("boiler_model"),
                "flow_temp": ot.get("bt"),
                "setpoint": ot.get("cs"),
                "modulation": ot.get("rml"),
                "dhw_setpoint": ot.get("ds"),
                "burner_flags": ot.get("s"),
                "faults": sorted(k for k, v in (boiler_raw.get("status") or {}).items() if v),
            }

            summary = {
                "device": {
                    "id": device_id,
                    "name": device.get("name"),
                    "active": device.get("is_active"),
                    "connected_to_server": io.get("connection-state", {}).get("connected_to_server"),
                    "channel": io.get("connection-state", {}).get("connection_channel"),
                    "wifi_rssi": io.get("wifi-state", {}).get("rssi"),
                    "gsm_level": io.get("gsm-state", {}).get("level"),
                    "voltage": io.get("voltage"),
                    "power_source": io.get("power-source"),
                },
                "boiler": boiler,
                "wired_temperature_sensors": temps,
                "radiosensors": radios,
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

        Анализирует (по реальным полям состояния, проверено 2026-11-05):
        - Аварийные флаги адаптера котла (boiler_fail, нет связи с котлом/адаптером).
        - Давление теплоносителя (аналоговый вход «Давление»).
        - Активный режим контуров — слетает после КАЖДОЙ перезагрузки прибора.
        - Расхождение температуры регулируемого датчика с целевой.
        - Датчики: аварийный флаг проводных, пропажа радиодатчиков (sensor_ok).
        - Связь с сервером и питание.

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

            problems = []
            warnings = []
            if is_legacy_thermostat(device):
                problems, warnings = legacy_diagnose(device)
                return json.dumps({
                    "device_id": device_id,
                    "device_name": device.get("name"),
                    "platform": "legacy_thermostat",
                    "diagnosis_time": int(time.time()),
                    "problems_count": len(problems),
                    "warnings_count": len(warnings),
                    "problems": problems,
                    "warnings": warnings,
                    "status": "critical" if problems else "warning" if warnings else "ok",
                }, ensure_ascii=False, indent=2)

            # Связь
            if not device.get("is_active"):
                problems.append({
                    "severity": "critical",
                    "area": "связь",
                    "message": "Устройство не в сети.",
                    "recommendation": "Проверить питание и SIM-карту или Wi-Fi.",
                })
            elif not io.get("connection-state", {}).get("connected_to_server", True):
                warnings.append({
                    "severity": "warning",
                    "area": "связь",
                    "message": "Прибор активен, но сейчас не подключён к серверу.",
                    "recommendation": "Проверить канал связи (Wi-Fi/GSM).",
                })

            # Аварийные флаги адаптера котла
            boiler = _extract_boiler(device)
            if not boiler:
                warnings.append({
                    "severity": "warning",
                    "area": "котёл",
                    "message": "Адаптер цифровой шины не найден — телеметрия и аварии котла недоступны.",
                    "recommendation": "Проверить настройку адаптера в веб-кабинете.",
                })
            else:
                fault_labels = {
                    "boiler_fail": "авария котла",
                    "no_boiler_connection": "нет связи с котлом по шине",
                    "no_adapter_connection": "нет связи с адаптером шины",
                    "no_valid_params": "адаптер не получает корректные параметры",
                    "event_connection_lost": "зафиксировано пропадание связи с адаптером",
                    "event_boiler_fail": "зафиксирована авария котла",
                }
                for flag, value in (boiler.get("status") or {}).items():
                    if value:
                        problems.append({
                            "severity": "critical",
                            "area": "котёл",
                            "message": f"Флаг «{fault_labels.get(flag, flag)}» активен.",
                            "recommendation": "Проверить котёл и подключение шины.",
                        })

            # Давление: аналоговый вход с «Давление» в имени
            # (поле voltage аналогового входа; пороги — в барах).
            for a in z3k_config.get("analog_inputs", []) or []:
                if "давление" not in str(a.get("name", "")).lower():
                    continue
                pressure = z3k_state.get(str(a.get("id")), {}).get("voltage")
                if pressure is None:
                    continue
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
                break

            # Контуры: активный режим и отклонение регулирования
            for c in z3k_config.get("heating_circuits", []):
                cs = z3k_state.get(str(c.get("id")), {})
                available = cs.get("heating_modes_with_heating_circuit") or []
                mode_id = cs.get("mode_id")
                if available and not mode_id:
                    problems.append({
                        "severity": "warning",
                        "area": f"контур «{c['name']}»",
                        "message": "Активный режим не выбран (слетел после перезагрузки прибора).",
                        "recommendation": "Включить режим командой SelectHeatingModeForCircuit "
                                          "(инструмент set_heating_mode).",
                    })
                target = cs.get("target_temp")
                sensor_id = cs.get("target_sensor_id")
                sensor_state = z3k_state.get(str(sensor_id), {}) if sensor_id else {}
                curr = sensor_state.get("curr_temp", sensor_state.get("temperature"))
                if curr is not None and target is not None:
                    diff = abs(curr - target)
                    if diff > 5:
                        warnings.append({
                            "severity": "warning",
                            "area": f"контур «{c['name']}»",
                            "message": f"Температура регулируемого датчика {curr}°C "
                                       f"далеко от целевой {target}°C (разница {diff:.1f}°C).",
                            "recommendation": "Убедиться, что котёл работает и режим настроен верно.",
                        })

            # Датчики: аварийный флаг проводных, пропажа радиодатчиков
            for t in z3k_config.get("wired_temperature_sensors", []):
                ts = z3k_state.get(str(t.get("id")), {})
                if ts.get("is_alarmed"):
                    problems.append({
                        "severity": "warning",
                        "area": f"датчик «{t['name']}»",
                        "message": "Проводной датчик в аварийном состоянии.",
                        "recommendation": "Проверить подключение датчика.",
                    })
            for r in z3k_config.get("radiosensors", []):
                rs = z3k_state.get(str(r.get("id")), {})
                if rs.get("sensor_ok") is False:
                    problems.append({
                        "severity": "warning",
                        "area": f"радиодатчик «{r['name']}»",
                        "message": "Радиодатчик не отвечает.",
                        "recommendation": "Проверить батарею датчика и радиомодуль.",
                    })

            # Охранные зоны в тревоге
            for z in z3k_config.get("guard_zones", []):
                zs = z3k_state.get(str(z.get("id")), {})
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

            if is_legacy_thermostat(device):
                hist = client.load_data([{
                    "device_id": device_id,
                    "data_types": ["thermostat_work", "temperature"],
                    "mintime": mintime,
                    "maxtime": now,
                }])
                resp = next((r for r in hist.get("responses", [])
                             if r.get("device_id") == device_id), {})
                return json.dumps({
                    "device_id": device_id,
                    "platform": "legacy_thermostat",
                    "period_hours": hours,
                    "notes": {
                        "heating_share": "доля времени с флагом нагрева fl",
                        "ch_share": "доля времени с запросом на отопление ch",
                        "work_time": "boiler_work_time из истории термостата "
                                     "(по наблюдениям 0–60, похоже на минуты работы за час)",
                    },
                    **legacy_history_analysis(resp.get("thermostat_work") or {},
                                              resp.get("temperature") or {},
                                              mintime, now),
                }, ensure_ascii=False, indent=2)

            sensors = device.get("z3k_config", {}).get("wired_temperature_sensors", [])
            therm_map = {t["id"]: t["name"] for t in sensors}

            # История температур (ключ массива — data_types, не type)
            requests = [
                {
                    "device_id": device_id,
                    "data_types": ["z3k_temperature"],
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

                    # Единый декодер дельта-массива (значения абсолютные)
                    readings = [val for _, val in _decode_timeseries(raw)]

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
