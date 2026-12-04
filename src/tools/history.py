"""
History & Events tools — Group 4
=================================
Tools for retrieving historical time-series data and the device event journal.

Data retrieval uses the ZONT API load_data method with data_types parameter.
All z3k time-series data is encoded as Delta-time Arrays:
    [[base_ts, value], [delta_ts, value], [delta_ts, value], ...]
    - First element: absolute Unix timestamp (UTC) + absolute value
    - Subsequent elements: time delta from previous timestamp + absolute value
    - Values are absolute (NOT deltas, NOT multiplied by 100)

Key insight from defanator/zont_api (https://github.com/defanator/zont_api):
    The z3k_boiler_adapter and z3k_heating_circuit types return a dict of named
    series per object ID, not a flat array. Each series key (bt, cs, rml, etc.)
    maps to its own Delta-time Array. This is different from z3k_temperature
    which returns a flat array directly.

Implemented tools:
    get_temperature_history       — wired temperature sensor history
    get_heating_circuit_history   — heating circuit state history
    get_radio_sensor_history      — radio sensor history (temp, humidity, battery, signal)
    get_boiler_history            — boiler OpenTherm telemetry (bt, cs, rml, ds, s)
    get_events                    — device event journal
    get_web_element_history       — custom control state history
"""

import json
import time
from typing import Any

from mcp.server.fastmcp import FastMCP

from tools.legacy import OT_LABELS, is_legacy_thermostat
from zont_client import ZontAPIError, ZontClient


def _decode_timeseries(raw: list) -> list[tuple[int, Any]]:
    """
    Decode a z3k Delta-time Array into a list of (timestamp, value) tuples.

    Real wire format (verified 2026-10-25 against live responses):
        [[absolute_ts, value], [-60, value], [-60, value], ...]
        - The first element of EVERY SEGMENT is an absolute Unix timestamp.
        - The array consists of multiple segments: a new segment starts at any
          element whose first value is itself an absolute timestamp
          (>= 100_000_000), e.g. after connection losses or firmware restarts.
        - Inside a segment, each step is a NEGATIVE delta: -60 means the next
          sample is 60 seconds LATER (timestamp = previous - delta).
        - Values are always absolute — not deltas, not scaled by 100.
          Значения могут быть и не числами (поле 's' котла — список флагов).

    This applies to all z3k data types: z3k_temperature, z3k_heating_circuit,
    z3k_radio_sensor, z3k_boiler_adapter, z3k_analog_input, z3k_web_element.

    Args:
        raw: Raw Delta-time Array from the ZONT API load_data response.

    Returns:
        List of (unix_timestamp, value) tuples, oldest first.
    """
    if not raw:
        return []
    result: list[tuple[int, Any]] = []
    prev_ts: int | None = None
    for i, item in enumerate(raw):
        d, val = item[0], item[1]
        if i == 0 or abs(d) >= 100_000_000:
            # Начало сегмента: абсолютная метка времени.
            prev_ts = d
        elif prev_ts is not None:
            # Шаг внутри сегмента: отрицательная дельта, время идёт вперёд.
            prev_ts -= d
        if prev_ts is not None:
            result.append((prev_ts, val))
    result.sort(key=lambda p: p[0])
    return result


def _thin_points(points: list, max_points: int | None) -> list:
    """Равномерно проредить ряд до max_points, сохраняя первый и последний.

    Суточная история минутных отсчётов — 1440+ точек; без прореживания
    ответ инструмента превышает бюджет протокола MCP (~50 КБ) и усекается.
    max_points=0 или None — вернуть ряд целиком.
    """
    if not max_points or max_points < 2 or len(points) <= max_points:
        return points
    step = (len(points) - 1) / (max_points - 1)
    indices = sorted({round(i * step) for i in range(max_points)})
    return [points[i] for i in indices]


def register(mcp: FastMCP, client: ZontClient) -> None:

    @mcp.tool()
    def get_temperature_history(
        device_id: int,
        hours: int = 24,
        sensor_ids: list[int | str] | None = None,
        max_points: int = 500,
    ) -> str:
        """
        Получить историю показаний датчиков температуры за указанный период.

        Параметры:
            device_id:  идентификатор устройства.
            hours:      глубина истории в часах (по умолчанию 24, максимум зависит
                        от тарифа: бесплатный — 3 месяца, платный — весь период).
            sensor_ids: список ID датчиков для фильтрации. Если не указан — все датчики.
            max_points: прореживание ряда до этого числа точек (равномерно,
                        первая и последняя сохраняются; 0 — без ограничения).
                        По умолчанию 500, чтобы ответ не усекался лимитом MCP.

        Данные раскодируются из формата Delta-time Array.
        Возвращает временные ряды: [{sensor_id, sensor_name, readings: [{ts, temp}]}];
        при прореживании добавляется поле thinned: true.
        У термостатов предыдущего поколения (ZONT H-1/H-1V и др.) id датчика —
        строковый uuid из get_sensors.
        """
        try:
            now = int(time.time())
            mintime = now - hours * 3600

            # Получить конфигурацию для имён датчиков.
            # Проводные датчики лежат в разделе wired_temperature_sensors
            # (имя «thermometers» — легаси, в z3k-конфигурации его нет).
            config_data = client.get_devices(load_io=False)
            devices = config_data.get("devices", [])
            device = next((d for d in devices if d.get("id") == device_id), None)
            if not device:
                return f"Устройство {device_id} не найдено."

            if is_legacy_thermostat(device):
                hist = client.load_data([{
                    "device_id": device_id,
                    "data_types": ["temperature"],
                    "mintime": mintime,
                    "maxtime": now,
                }])
                resp = next((r for r in hist.get("responses", [])
                             if r.get("device_id") == device_id), {})
                wanted = {str(i) for i in sensor_ids} if sensor_ids else None
                result = []
                for uuid, item in (resp.get("temperature") or {}).items():
                    if wanted and uuid not in wanted:
                        continue
                    decoded = _decode_timeseries(item.get("temperature") or [])
                    readings = _thin_points(decoded, max_points)
                    result.append({
                        "sensor_id": uuid,
                        "sensor_name": item.get("name"),
                        "readings_count": len(decoded),
                        "thinned": len(readings) < len(decoded),
                        "readings": [{"ts": ts, "temp": round(val, 2)}
                                     for ts, val in readings if val is not None],
                    })
                if not result:
                    return "Датчики не найдены."
                return json.dumps(result, ensure_ascii=False, separators=(",", ":"))

            sensors = device.get("z3k_config", {}).get("wired_temperature_sensors", [])
            therm_map = {t["id"]: t["name"] for t in sensors}

            if sensor_ids:
                target_ids = [i for i in sensor_ids if i in therm_map]
            else:
                target_ids = list(therm_map.keys())

            if not target_ids:
                return "Датчики не найдены."

            # Запросить историю
            requests = [
                {
                    "device_id": device_id,
                    "data_types": ["z3k_temperature"],
                    "mintime": mintime,
                    "maxtime": now,
                }
            ]
            hist_data = client.load_data(requests)

            if not hist_data.get("ok", True):
                return json.dumps({
                    "device_id": device_id,
                    "readings": [],
                    "note": "API вернул ok=false (error=0): данные z3k_temperature не накапливаются для этого устройства.",
                }, ensure_ascii=False, indent=2)

            result = []
            for resp in hist_data.get("responses", []):
                if resp.get("device_id") != device_id:
                    continue
                z3k_temp = resp.get("z3k_temperature", {})
                for sid in target_ids:
                    raw = z3k_temp.get(str(sid), z3k_temp.get(sid, []))
                    decoded = _decode_timeseries(raw)
                    readings = _thin_points(decoded, max_points)
                    result.append({
                        "sensor_id": sid,
                        "sensor_name": therm_map.get(sid, f"Датчик {sid}"),
                        "readings_count": len(decoded),
                        "thinned": len(readings) < len(decoded),
                        "readings": [
                            {"ts": ts, "temp": round(val, 2)}
                            for ts, val in readings
                        ],
                    })

            # Компактный вывод: ряды большие, форматирование с отступами
            # раздувает ответ в ~9 раз и упирается в лимит MCP.
            return json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def get_heating_circuit_history(
        device_id: int,
        circuit_id: int,
        hours: int = 24,
        max_points: int = 500,
    ) -> str:
        """
        Получить историю состояний отопительного контура за указанный период.

        Параметры:
            device_id:  идентификатор устройства.
            circuit_id: идентификатор контура.
            hours:      глубина истории в часах (по умолчанию 24).
            max_points: прореживание ряда (0 — без ограничения; по умолчанию 500).

        Возвращает историю целевых температур и режимов работы контура.
        """
        try:
            now = int(time.time())
            mintime = now - hours * 3600

            requests = [
                {
                    "device_id": device_id,
                    "data_types": ["z3k_heating_circuit"],
                    "mintime": mintime,
                    "maxtime": now,
                }
            ]
            hist_data = client.load_data(requests)

            # ok=False с error=0 — данные не накапливаются для этого типа/устройства
            if not hist_data.get("ok", True):
                return json.dumps({
                    "device_id": device_id,
                    "circuit_id": circuit_id,
                    "readings": [],
                    "note": "z3k_heating_circuit: нет данных для этого устройства",
                }, ensure_ascii=False, indent=2)

            result = {}
            for resp in hist_data.get("responses", []):
                if resp.get("device_id") != device_id:
                    continue
                circuit_hist = resp.get("z3k_heating_circuit", {})
                raw = circuit_hist.get(str(circuit_id), circuit_hist.get(circuit_id, []))
                decoded = _decode_timeseries(raw)
                readings = _thin_points(decoded, max_points)
                result = {
                    "device_id": device_id,
                    "circuit_id": circuit_id,
                    "period_hours": hours,
                    "readings_count": len(decoded),
                    "thinned": len(readings) < len(decoded),
                    "readings": [
                        {"ts": ts, "value": round(val, 2)}
                        for ts, val in readings
                    ],
                }
                break

            if not result:
                result = {"device_id": device_id, "circuit_id": circuit_id, "readings": []}

            return json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def get_radio_sensor_history(
        device_id: int,
        sensor_id: int,
        hours: int = 24,
        max_points: int = 500,
    ) -> str:
        """
        Получить историю показаний беспроводного радиодатчика.

        Параметры:
            device_id:  идентификатор устройства.
            sensor_id:  идентификатор радиодатчика.
            hours:      глубина истории в часах (по умолчанию 24).
            max_points: прореживание каждой серии (0 — без ограничения;
                        по умолчанию 500).

        Формат ответа (проверен на живых данных 2026-11-05): серии
        temperature (°C), humidity (%), battery (В), dbm (уровень сигнала),
        flags — каждая в виде дельта-массива с шагом ~9 минут.
        """
        try:
            now = int(time.time())
            mintime = now - hours * 3600

            requests = [
                {
                    "device_id": device_id,
                    "data_types": ["z3k_radio_sensor"],
                    "mintime": mintime,
                    "maxtime": now,
                }
            ]
            hist_data = client.load_data(requests)

            if not hist_data.get("ok", True):
                return json.dumps({
                    "device_id": device_id,
                    "sensor_id": sensor_id,
                    "series": {},
                    "note": "API вернул ok=false (error=0): данные z3k_radio_sensor не накапливаются для этого устройства.",
                }, ensure_ascii=False, indent=2)

            result = {"device_id": device_id, "sensor_id": sensor_id, "series": {}}
            for resp in hist_data.get("responses", []):
                if resp.get("device_id") != device_id:
                    continue
                radio_hist = resp.get("z3k_radio_sensor", {})
                raw = radio_hist.get(str(sensor_id), radio_hist.get(sensor_id))
                if isinstance(raw, dict):
                    # Радиодатчик возвращает НЕСКОЛЬКО именованных серий
                    # (как адаптер котла), а не один плоский массив.
                    for key, series_raw in raw.items():
                        if not isinstance(series_raw, list) or not series_raw:
                            continue
                        decoded = _decode_timeseries(series_raw)
                        readings = _thin_points(decoded, max_points)
                        result["series"][key] = {
                            "count": len(decoded),
                            "thinned": len(readings) < len(decoded),
                            "readings": [
                                {"ts": ts,
                                 "value": round(val, 2) if isinstance(val, (int, float)) else val}
                                for ts, val in readings
                            ],
                        }
                elif isinstance(raw, list):
                    decoded = _decode_timeseries(raw)
                    readings = _thin_points(decoded, max_points)
                    result["series"]["value"] = {
                        "count": len(decoded),
                        "thinned": len(readings) < len(decoded),
                        "readings": [
                            {"ts": ts,
                             "value": round(val, 2) if isinstance(val, (int, float)) else val}
                            for ts, val in readings
                        ],
                    }
                break

            return json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def get_boiler_history(
        device_id: int,
        hours: int = 24,
        max_points: int = 500,
    ) -> str:
        """
        Получить историю телеметрии котла по цифровой шине (OpenTherm / E-Bus).

        Параметры:
            device_id:  идентификатор устройства.
            hours:      глубина истории в часах (по умолчанию 24).
            max_points: прореживание каждой серии (0 — без ограничения;
                        по умолчанию 500, чтобы ответ не усекался лимитом MCP).

        Возвращает временные ряды по ключам:
            bt   — фактическая температура теплоносителя (°C)
            cs   — расчётная температура подачи — уставка котла (°C)
            rml  — уровень модуляции горелки (%)
            ds   — расчётная температура ГВС (°C)
            s    — статус горелки (список флагов: ch=отопление, dhw=ГВС, flame=горелка)

        Данные доступны только если адаптер цифровой шины подключён к котлу.
        У термостатов предыдущего поколения (ZONT H-1/H-1V и др.) данные берутся
        из истории thermostat_work: ряды OpenTherm (bt, cs, rml, wp, rwt, s),
        а также boiler_work_time, target_temp, power, fail.
        """
        try:
            now = int(time.time())
            mintime = now - hours * 3600

            # Найти ID адаптера котла
            config_data = client.get_devices(load_io=False)
            devices = config_data.get("devices", [])
            device = next((d for d in devices if d.get("id") == device_id), None)
            if not device:
                return f"Устройство {device_id} не найдено."

            if is_legacy_thermostat(device):
                hist = client.load_data([{
                    "device_id": device_id,
                    "data_types": ["thermostat_work"],
                    "mintime": mintime,
                    "maxtime": now,
                }])
                resp = next((r for r in hist.get("responses", [])
                             if r.get("device_id") == device_id), {})
                tw = resp.get("thermostat_work") or {}
                extra_labels = {
                    "boiler_work_time": "время работы котла (0–60, похоже на мин/час)",
                    "target_temp": "целевая температура (°C)",
                    "power": "питание котла",
                    "fail": "авария котла",
                    "thermostat_mode": "режим термостата (код)",
                    "dhw_t": "уставка ГВС (°C)",
                    "gate": "шлюз OpenTherm",
                }
                flat = {**{k: v for k, v in tw.items() if isinstance(v, list)},
                        **{k: v for k, v in (tw.get("ot") or {}).items()
                           if isinstance(v, list)}}
                series = {}
                for key, raw in flat.items():
                    decoded = _decode_timeseries(raw)
                    if not decoded:
                        continue
                    thinned = _thin_points(decoded, max_points)
                    series[key] = {
                        "label": OT_LABELS.get(key) or extra_labels.get(key, key),
                        "count": len(decoded),
                        "thinned": len(thinned) < len(decoded),
                        "readings": [
                            {"ts": ts,
                             "value": round(v, 2) if isinstance(v, float) else v}
                            for ts, v in thinned
                        ],
                    }
                result = {
                    "device_id": device_id,
                    "platform": "legacy_thermostat",
                    "period_hours": hours,
                    "series": series,
                }
                if not series:
                    result["note"] = f"Данных thermostat_work не найдено за {hours} часов."
                return json.dumps(result, ensure_ascii=False, separators=(",", ":"))

            adapters = device.get("z3k_config", {}).get("boiler_adapters", [])
            if not adapters:
                return json.dumps({
                    "device_id": device_id,
                    "series": {},
                    "note": "Адаптер цифровой шины не найден в конфигурации устройства.",
                }, ensure_ascii=False, indent=2)

            adapter = adapters[0]
            adapter_id = adapter.get("id")
            adapter_name = adapter.get("name", f"Адаптер {adapter_id}")
            boiler_model = adapter.get("boiler_model", "неизвестно")

            hist_data = client.load_data([{
                "device_id": device_id,
                "data_types": ["z3k_boiler_adapter"],
                "mintime": mintime,
                "maxtime": now,
            }])

            if not hist_data.get("ok", True):
                return json.dumps({
                    "device_id": device_id,
                    "adapter_id": adapter_id,
                    "series": {},
                    "note": "API ok=false, error=0: данные z3k_boiler_adapter не накоплены.",
                }, ensure_ascii=False, indent=2)

            result = {
                "device_id": device_id,
                "adapter_id": adapter_id,
                "adapter_name": adapter_name,
                "boiler_model": boiler_model,
                "period_hours": hours,
                "series": {},
            }

            # Расшифровка ключей телеметрии
            key_labels = {
                "bt":  "температура теплоносителя (°C)",
                "cs":  "уставка подачи (°C)",
                "rml": "модуляция горелки (%)",
                "ds":  "уставка ГВС (°C)",
                "rwt": "температура обратки (°C)",
                "ot":  "уличная температура (°C)",
                "dt":  "температура ГВС факт (°C)",
                "wp":  "давление теплоносителя (бар)",
                "fr":  "расход ГВС (л/мин)",
                "s":   "статус горелки",
            }

            for resp in hist_data.get("responses", []):
                if resp.get("device_id") != device_id:
                    continue
                ba = resp.get("z3k_boiler_adapter", {})
                raw_adapter = ba.get(str(adapter_id), ba.get(adapter_id))
                if raw_adapter is None or not isinstance(raw_adapter, dict):
                    break

                for series_key, series_raw in raw_adapter.items():
                    if not isinstance(series_raw, list) or not series_raw:
                        continue

                    # Единый декодер дельта-массива: сегменты с абсолютными
                    # метками, отрицательные дельты внутри сегмента.
                    # Значения могут быть числами или списками (поле s — статус).
                    decoded = _decode_timeseries(series_raw)
                    thinned = _thin_points(decoded, max_points)

                    # Форматируем значения
                    formatted = []
                    for ts, val in thinned:
                        if isinstance(val, (int, float)):
                            formatted.append({"ts": ts, "value": round(val, 2)})
                        else:
                            # Список флагов (поле s)
                            formatted.append({"ts": ts, "value": val})

                    result["series"][series_key] = {
                        "label": key_labels.get(series_key, series_key),
                        "count": len(decoded),
                        "thinned": len(thinned) < len(decoded),
                        "readings": formatted,
                    }
                break

            if not result["series"]:
                result["note"] = f"Данных по адаптеру {adapter_id} не найдено за {hours} часов."

            return json.dumps(result, ensure_ascii=False, separators=(",", ":"))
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
                         Возможные типы: "boiler_error", "mode_change", "alarm",
                         "connectivity", "power", "sensor", "guard", "temperature_alert".

        Журнал событий содержит аварии котла, смены режимов, срабатывания охраны,
        пропадания питания и связи.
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
        max_points: int = 500,
    ) -> str:
        """
        Получить историю состояний пользовательского элемента управления (кнопки/переключателя).

        Параметры:
            device_id:  идентификатор устройства.
            element_id: идентификатор элемента управления.
            hours:      глубина истории в часах (по умолчанию 24).
            max_points: прореживание ряда (0 — без ограничения; по умолчанию 500).
        """
        try:
            now = int(time.time())
            mintime = now - hours * 3600

            requests = [
                {
                    "device_id": device_id,
                    "data_types": ["z3k_web_element"],
                    "mintime": mintime,
                    "maxtime": now,
                }
            ]
            hist_data = client.load_data(requests)

            if not hist_data.get("ok", True):
                return json.dumps({
                    "device_id": device_id,
                    "element_id": element_id,
                    "readings": [],
                    "note": "API вернул ok=false (error=0): данные z3k_web_element не накапливаются для этого устройства.",
                }, ensure_ascii=False, indent=2)

            result = {"device_id": device_id, "element_id": element_id, "readings": []}
            for resp in hist_data.get("responses", []):
                if resp.get("device_id") != device_id:
                    continue
                elem_hist = resp.get("z3k_web_element", {})
                raw = elem_hist.get(str(element_id), elem_hist.get(element_id, []))
                decoded = _decode_timeseries(raw)
                readings = _thin_points(decoded, max_points)
                result["readings_count"] = len(decoded)
                result["thinned"] = len(readings) < len(decoded)
                result["readings"] = [
                    {"ts": ts, "value": round(val, 2)}
                    for ts, val in readings
                ]
                break

            return json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        except ZontAPIError as e:
            return f"Ошибка API: {e}"
