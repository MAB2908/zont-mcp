"""
Инструменты группы «История и события».
Группа 4: журнал событий, история температур и состояний контуров, GPS-трек.

v1.1 — исправлен парсер:
  - _decode_timeseries: метки дельта-кодированы, значения абсолютные (не дельты, не /100)
  - get_heating_circuit_history: z3k_heating_circuit возвращает dict рядов, не плоский массив
  - get_radio_sensor_history: z3k_radio_sensor возвращает dict рядов, не плоский массив
  - get_web_element_history: обработка обоих вариантов (dict и list)
"""

import json
import time
from mcp.server.fastmcp import FastMCP
from zont_client import ZontClient, ZontAPIError


def _decode_timeseries(raw: list) -> list[tuple[int, float]]:
    """
    Раскодировать временной ряд из Delta-time Array в список (timestamp, value).

    Формат: [[base_ts, abs_val], [delta_ts, abs_val], ...]
    - Временные метки дельта-кодированы: каждая следующая = предыдущая + delta_ts
    - Значения абсолютные — не дельты, не умножены на 100
    """
    if not raw:
        return []
    result = []
    ts = raw[0][0]
    result.append((ts, raw[0][1]))
    for delta_ts, abs_val in raw[1:]:
        ts += delta_ts
        result.append((ts, abs_val))
    return result


def register(mcp: FastMCP, client: ZontClient) -> None:

    @mcp.tool()
    def get_temperature_history(
        device_id: int,
        hours: int = 24,
        sensor_ids: list[int] | None = None,
    ) -> str:
        """
        Получить историю показаний датчиков температуры за указанный период.

        Параметры:
            device_id:  идентификатор устройства.
            hours:      глубина истории в часах (по умолчанию 24).
            sensor_ids: список ID датчиков для фильтрации. Если не указан — все датчики.

        Возвращает временные ряды: [{sensor_id, sensor_name, readings: [{ts, temp}]}].
        """
        try:
            now = int(time.time())
            mintime = now - hours * 3600

            config_data = client.get_devices(load_io=False)
            devices = config_data.get("devices", [])
            device = next((d for d in devices if d.get("id") == device_id), None)
            if not device:
                return f"Устройство {device_id} не найдено."

            thermometers = device.get("z3k_config", {}).get("thermometers", [])
            therm_map = {t["id"]: t["name"] for t in thermometers}

            if sensor_ids:
                target_ids = [i for i in sensor_ids if i in therm_map]
            else:
                target_ids = list(therm_map.keys())

            if not target_ids:
                return json.dumps({
                    "device_id": device_id,
                    "readings": [],
                    "note": "Датчики температуры не найдены в z3k_config.thermometers.",
                }, ensure_ascii=False, indent=2)

            hist_data = client.load_data([{
                "device_id": device_id,
                "data_types": ["z3k_temperature"],
                "mintime": mintime,
                "maxtime": now,
            }])

            if not hist_data.get("ok", True):
                return json.dumps({
                    "device_id": device_id,
                    "readings": [],
                    "note": "API ok=false, error=0: данные z3k_temperature не накоплены.",
                }, ensure_ascii=False, indent=2)

            result = []
            for resp in hist_data.get("responses", []):
                if resp.get("device_id") != device_id:
                    continue
                z3k_temp = resp.get("z3k_temperature", {})
                for sid in target_ids:
                    raw = z3k_temp.get(str(sid), z3k_temp.get(sid, []))
                    readings = _decode_timeseries(raw)
                    result.append({
                        "sensor_id": sid,
                        "sensor_name": therm_map.get(sid, f"Датчик {sid}"),
                        "readings_count": len(readings),
                        "readings": [
                            {"ts": ts, "temp": round(val, 2)}
                            for ts, val in readings
                        ],
                    })

            return json.dumps(result, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def get_heating_circuit_history(
        device_id: int,
        circuit_id: int,
        hours: int = 24,
    ) -> str:
        """
        Получить историю состояний отопительного контура за указанный период.

        Параметры:
            device_id:  идентификатор устройства.
            circuit_id: идентификатор контура.
            hours:      глубина истории в часах (по умолчанию 24).

        Возвращает временные ряды по ключам:
            setpoint_temp — уставка температуры
            target_temp   — целевая температура
            worktime      — время работы горелки (секунды)
            status        — статус контура (0/1)
            mode_id       — идентификатор активного режима
        """
        try:
            now = int(time.time())
            mintime = now - hours * 3600

            hist_data = client.load_data([{
                "device_id": device_id,
                "data_types": ["z3k_heating_circuit"],
                "mintime": mintime,
                "maxtime": now,
            }])

            if not hist_data.get("ok", True):
                return json.dumps({
                    "device_id": device_id,
                    "circuit_id": circuit_id,
                    "series": {},
                    "note": "API ok=false, error=0: данные z3k_heating_circuit не накоплены.",
                }, ensure_ascii=False, indent=2)

            result = {
                "device_id": device_id,
                "circuit_id": circuit_id,
                "period_hours": hours,
                "series": {},
            }

            for resp in hist_data.get("responses", []):
                if resp.get("device_id") != device_id:
                    continue
                circuit_data = resp.get("z3k_heating_circuit", {})
                raw_circuit = circuit_data.get(str(circuit_id), circuit_data.get(circuit_id))
                if raw_circuit is None:
                    break
                if isinstance(raw_circuit, dict):
                    for series_key, series_raw in raw_circuit.items():
                        if isinstance(series_raw, list):
                            decoded = _decode_timeseries(series_raw)
                            result["series"][series_key] = [
                                {"ts": ts, "value": round(val, 3) if isinstance(val, float) else val}
                                for ts, val in decoded
                            ]
                            result["series"][f"{series_key}_count"] = len(decoded)
                elif isinstance(raw_circuit, list):
                    decoded = _decode_timeseries(raw_circuit)
                    result["series"]["value"] = [
                        {"ts": ts, "value": round(val, 2)}
                        for ts, val in decoded
                    ]
                break

            if not result["series"]:
                result["note"] = f"Данных по контуру {circuit_id} не найдено за {hours} часов."

            return json.dumps(result, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def get_radio_sensor_history(
        device_id: int,
        sensor_id: int,
        hours: int = 24,
    ) -> str:
        """
        Получить историю показаний беспроводного радиодатчика.

        Параметры:
            device_id: идентификатор устройства.
            sensor_id: идентификатор радиодатчика.
            hours:     глубина истории в часах (по умолчанию 24).

        Возвращает временные ряды по ключам:
            temperature — температура (°C)
            humidity    — влажность (%)
            battery     — напряжение батареи (В)
            dbm         — уровень сигнала (dBm)
            flags       — флаги состояния
        """
        try:
            now = int(time.time())
            mintime = now - hours * 3600

            hist_data = client.load_data([{
                "device_id": device_id,
                "data_types": ["z3k_radio_sensor"],
                "mintime": mintime,
                "maxtime": now,
            }])

            if not hist_data.get("ok", True):
                return json.dumps({
                    "device_id": device_id,
                    "sensor_id": sensor_id,
                    "series": {},
                    "note": "API ok=false, error=0: данные z3k_radio_sensor не накоплены.",
                }, ensure_ascii=False, indent=2)

            result = {
                "device_id": device_id,
                "sensor_id": sensor_id,
                "period_hours": hours,
                "series": {},
            }

            for resp in hist_data.get("responses", []):
                if resp.get("device_id") != device_id:
                    continue
                radio_data = resp.get("z3k_radio_sensor", {})
                raw_sensor = radio_data.get(str(sensor_id), radio_data.get(sensor_id))
                if raw_sensor is None:
                    break
                if isinstance(raw_sensor, dict):
                    for series_key, series_raw in raw_sensor.items():
                        if isinstance(series_raw, list):
                            decoded = _decode_timeseries(series_raw)
                            result["series"][series_key] = [
                                {"ts": ts, "value": round(val, 3) if isinstance(val, float) else val}
                                for ts, val in decoded
                            ]
                            result["series"][f"{series_key}_count"] = len(decoded)
                elif isinstance(raw_sensor, list):
                    decoded = _decode_timeseries(raw_sensor)
                    result["series"]["value"] = [
                        {"ts": ts, "value": round(val, 2)}
                        for ts, val in decoded
                    ]
                break

            if not result["series"]:
                result["note"] = f"Данных по датчику {sensor_id} не найдено за {hours} часов."

            return json.dumps(result, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def get_boiler_history(
        device_id: int,
        hours: int = 24,
    ) -> str:
        """
        Получить историю телеметрии котла по цифровой шине (OpenTherm).

        Параметры:
            device_id: идентификатор устройства.
            hours:     глубина истории в часах (по умолчанию 24).

        Возвращает временные ряды по ключам:
            bt   - температура теплоносителя (C)
            cs   - уставка подачи котла (C)
            rml  - модуляция горелки (%)
            ds   - уставка ГВС (C)
            s    - статус горелки (ch=отопление, dhw=ГВС)
        """
        try:
            now = int(time.time())
            mintime = now - hours * 3600

            config_data = client.get_devices(load_io=False)
            devices = config_data.get("devices", [])
            device = next((d for d in devices if d.get("id") == device_id), None)
            if not device:
                return f"Устройство {device_id} не найдено."

            adapters = device.get("z3k_config", {}).get("boiler_adapters", [])
            if not adapters:
                return json.dumps({"device_id": device_id, "series": {}, "note": "Адаптер цифровой шины не найден."}, ensure_ascii=False)

            adapter = adapters[0]
            adapter_id = adapter.get("id")

            hist_data = client.load_data([{
                "device_id": device_id,
                "data_types": ["z3k_boiler_adapter"],
                "mintime": mintime,
                "maxtime": now,
            }])

            if not hist_data.get("ok", True):
                return json.dumps({"device_id": device_id, "adapter_id": adapter_id, "series": {}, "note": "ok=false, error=0: данные не накоплены."}, ensure_ascii=False)

            key_labels = {
                "bt": "температура теплоносителя (C)",
                "cs": "уставка подачи (C)",
                "rml": "модуляция горелки (%)",
                "ds": "уставка ГВС (C)",
                "rwt": "температура обратки (C)",
                "ot": "уличная температура (C)",
                "dt": "температура ГВС факт (C)",
                "wp": "давление (бар)",
                "fr": "расход ГВС (л/мин)",
                "s": "статус горелки",
            }

            result = {
                "device_id": device_id,
                "adapter_id": adapter_id,
                "adapter_name": adapter.get("name"),
                "boiler_model": adapter.get("boiler_model"),
                "period_hours": hours,
                "series": {},
            }

            for resp in hist_data.get("responses", []):
                if resp.get("device_id") != device_id:
                    continue
                ba = resp.get("z3k_boiler_adapter", {})
                raw_adapter = ba.get(str(adapter_id), ba.get(adapter_id))
                if not raw_adapter or not isinstance(raw_adapter, dict):
                    break
                for series_key, series_raw in raw_adapter.items():
                    if not isinstance(series_raw, list) or not series_raw:
                        continue
                    decoded = []
                    ts = series_raw[0][0]
                    decoded.append((ts, series_raw[0][1]))
                    for delta_ts, abs_val in series_raw[1:]:
                        ts += delta_ts
                        decoded.append((ts, abs_val))
                    readings = []
                    for ts, val in decoded:
                        if isinstance(val, (int, float)):
                            readings.append({"ts": ts, "value": round(val, 2)})
                        else:
                            readings.append({"ts": ts, "value": val})
                    result["series"][series_key] = {
                        "label": key_labels.get(series_key, series_key),
                        "count": len(readings),
                        "readings": readings,
                    }
                break

            if not result["series"]:
                result["note"] = f"Данных по адаптеру {adapter_id} не найдено за {hours} часов."

            return json.dumps(result, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def get_events(
        device_id: int,
        hours: int = 24,
        event_types: list[str] | None = None,
    ) -> str:
        """
        Получить журнал событий устройства за указанный период.

        Параметры:
            device_id:   идентификатор устройства.
            hours:       глубина журнала в часах (по умолчанию 24).
            event_types: список типов событий для фильтрации. Если не указан — все события.
        """
        try:
            now = int(time.time())
            mintime = now - hours * 3600

            data = client.get_events(
                device_id=device_id,
                mintime=mintime,
                maxtime=now,
                only=event_types,
            )

            events = data.get("events", [])
            return json.dumps({
                "device_id": device_id,
                "period_hours": hours,
                "events_count": len(events),
                "events": events,
            }, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def get_web_element_history(
        device_id: int,
        element_id: int,
        hours: int = 24,
    ) -> str:
        """
        Получить историю состояний пользовательского элемента управления.

        Параметры:
            device_id:  идентификатор устройства.
            element_id: идентификатор элемента управления.
            hours:      глубина истории в часах (по умолчанию 24).
        """
        try:
            now = int(time.time())
            mintime = now - hours * 3600

            hist_data = client.load_data([{
                "device_id": device_id,
                "data_types": ["z3k_web_element"],
                "mintime": mintime,
                "maxtime": now,
            }])

            if not hist_data.get("ok", True):
                return json.dumps({
                    "device_id": device_id,
                    "element_id": element_id,
                    "readings": [],
                    "note": "API ok=false, error=0: данные z3k_web_element не накоплены.",
                }, ensure_ascii=False, indent=2)

            result = {
                "device_id": device_id,
                "element_id": element_id,
                "period_hours": hours,
                "readings": [],
            }

            for resp in hist_data.get("responses", []):
                if resp.get("device_id") != device_id:
                    continue
                elem_hist = resp.get("z3k_web_element", {})
                raw = elem_hist.get(str(element_id), elem_hist.get(element_id))
                if raw is None:
                    break
                if isinstance(raw, dict):
                    for series_key, series_raw in raw.items():
                        if isinstance(series_raw, list):
                            decoded = _decode_timeseries(series_raw)
                            result["readings"] = [
                                {"ts": ts, "value": round(val, 2) if isinstance(val, float) else val}
                                for ts, val in decoded
                            ]
                            result["readings_count"] = len(decoded)
                            break
                elif isinstance(raw, list):
                    decoded = _decode_timeseries(raw)
                    result["readings"] = [
                        {"ts": ts, "value": round(val, 2) if isinstance(val, float) else val}
                        for ts, val in decoded
                    ]
                    result["readings_count"] = len(decoded)
                break

            return json.dumps(result, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"
