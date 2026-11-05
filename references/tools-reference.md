# ZONT MCP — Tool reference / Справочник инструментов

The complete list of the server's 38 tools by group.
Descriptions are given in English and Russian.
Полный список инструментов сервера по группам; описания на английском и русском.

---

## Group 1. Devices & state / Группа 1. Устройства и состояние

| Tool | Parameters | Description / Описание |
|---|---|---|
| `get_devices` | — | All devices in the account with a summary / Список всех устройств в аккаунте с конфигурацией. Call first to obtain `device_id` / Вызывайте первым для получения `device_id` |
| `get_device_state` | device_id | Full current state: sensors, circuits, boiler, connection, power / Полное текущее состояние: датчики, контуры, котёл, связь, питание |
| `get_heating_circuits` | device_id | Circuits with available modes, target temps, ranges / Контуры отопления с доступными режимами, целевыми температурами, диапазонами |
| `get_boiler_errors` | device_id | Boiler and bus-adapter faults + live telemetry / Аварии котла и адаптера шины + текущая телеметрия |
| `get_sensors` | device_id | All sensors: wired, analog, radio, analog inputs / Все датчики: проводные, аналоговые, радиодатчики, аналоговые входы |

## Group 2. Heating control / Группа 2. Управление отоплением

| Tool | Parameters | Description / Описание |
|---|---|---|
| `set_heating_mode` | device_id, circuit_id, mode_id | Mode in one circuit (`SelectHeatingModeForCircuit`) / Режим в конкретном контуре |
| `set_heating_mode_all` | device_id, mode_id | Mode in all circuits (`SelectHeatingMode`) / Режим во всех контурах |
| `set_target_temperature` | device_id, circuit_id, target_temp | Manual target-temperature override (`TargetTemperature`); priority over the mode, until next mode switch / Временная коррекция целевой температуры; приоритет над режимом, до следующей смены режима |
| `set_dhw_temperature` | device_id, circuit_id, target_temp | NOT supported by the z3k protocol — returns an explanation / НЕ поддерживается протоколом z3k — возвращает пояснение |
| `update_mode_temperatures` | device_id, circuit_id, mode_id, target_temp | NOT supported — mode temperatures are a config edit, not a command / НЕ поддерживается — температуры режимов меняются правкой конфигурации, не командой |
| `update_device_settings` | device_id, device_settings | Scalar device fields only (name, note…) / Только скалярные поля устройства (имя, заметка…) |

## Group 3. I/O & guard / Группа 3. Входы/выходы и охрана

| Tool | Parameters | Description / Описание |
|---|---|---|
| `set_relay` | device_id, portname, enabled | Relay on/off / Управление реле (вкл/выкл) |
| `set_io_port_value` | device_id, portname, port_type, value | Arbitrary I/O port value / Произвольное значение входа/выхода |
| `send_custom_command` | device_id, command_id | Custom command from the cabinet config / Пользовательская команда из настроек кабинета |
| `get_custom_controls` | device_id | Custom commands and web controls list / Список пользовательских команд и элементов управления |
| `get_guard_zones` | device_id | Guard zones with state / Охранные зоны и их состояние |
| `set_guard_zone` | device_id, zone_id, enable | Arm/disarm a zone / Постановка/снятие зоны с охраны |

## Group 4. History & events / Группа 4. История и события

All history tools: `hours` — depth in hours (default 24); `max_points` — uniform
thinning (default 500, 0 = unlimited), thinned series marked `thinned: true`.
Timestamps are Unix (UTC), already decoded.
Во всех инструментах истории: `hours` — глубина в часах (по умолчанию 24);
`max_points` — равномерное прореживание (по умолчанию 500, 0 — без ограничения).

| Tool | Parameters | Description / Описание |
|---|---|---|
| `get_temperature_history` | device_id, hours, sensor_ids?, max_points | Wired sensor temperature history / История температур проводных датчиков |
| `get_heating_circuit_history` | device_id, circuit_id, hours, max_points | Circuit target-temperature history / История состояний контура |
| `get_radio_sensor_history` | device_id, sensor_id, hours, max_points | Radio sensor series: temperature, humidity, battery, dbm, flags / Серии радиодатчика: температура, влажность, батарея, сигнал, флаги |
| `get_boiler_history` | device_id, hours, max_points | Boiler OpenTherm telemetry: `bt`, `cs`, `rml`, `ds`, `s` (+`rwt`, `ot`, `dt`, `wp`, `fr` when transmitted) / Телеметрия котла по шине: теплоноситель, уставка, модуляция, ГВС, статус |
| `get_events` | device_id, hours, event_types? | Event journal: faults, mode changes, guard, power, connectivity / Журнал событий: аварии, смены режимов, охрана, питание, связь |
| `get_web_element_history` | device_id, element_id, hours, max_points | Custom control state history / История состояний элемента управления |

## Group 5. Analytics / Группа 5. Аналитика и диагностика

| Tool | Parameters | Description / Описание |
|---|---|---|
| `get_system_summary` | device_id | Everything at a glance: boiler, sensors, circuits, guard, connection / Полный снимок системы одним запросом |
| `diagnose_heating` | device_id | Known failure signatures with recommendations / Диагностика по известным признакам отказов с рекомендациями |
| `get_energy_analysis` | device_id, hours | Per-sensor avg/min/max over a period (default 168 h) / Среднее/мин/макс по датчикам за период (по умолчанию 168 ч) |

## Group 6. Configuration / Группа 6. Настройки конфигурации

Write tools back up the previous config to `zont_config_backups/` and verify the
change by re-reading (response contains `before`, `after`, `ok`, `backup_file`).
Инструменты записи сохраняют резервную копию и проверяют применение
перечитыванием (в ответе `before`, `after`, `ok`, `backup_file`).

| Tool | Parameters | Description / Описание |
|---|---|---|
| `get_config` | device_id, section?, reveal_secrets? | z3k configuration, whole or by section; passwords masked by default / Конфигурация z3k целиком или по разделам; пароли по умолчанию скрыты |
| `update_heating_circuit_settings` | device_id, circuit_id, settings | Circuit: supply limits, hysteresis, burner delays… / Контур: границы уставки подачи, гистерезис, задержки горелки… |
| `update_heating_mode_settings` | device_id, mode_id, settings | Mode numeric parameters / Числовые параметры режима |
| `update_sensor_settings` | device_id, sensor_type, sensor_id, settings | Thresholds, notifications, calibration / Пороги, уведомления, калибровка датчика |
| `update_weather_curve` | device_id, circuit_id, points, curve_id?, name? | Weather curve in °C pairs `[outdoor, supply]` (section `pzas`, g2dk encoding handled internally) / Кривая ПЗА парами °C [улица, подача] (раздел pzas; кодировка обрабатывается автоматически) |
| `set_device_name` | device_id, name, note? | Device name and note / Название и заметка устройства |

## Group 7. Commands & archives / Группа 7. Команды и архивы

| Tool | Parameters | Description / Описание |
|---|---|---|
| `set_temporary_heating_mode` | device_id, mode_id, duration_minutes, hour?, minute? | Temporary mode with auto-revert / Временный режим с автовозвратом |
| `reset_temporary_heating_mode` | device_id, mode_id | Cancel a temporary mode / Отмена временного режима |
| `run_scenario` | device_id, scenario_id | Run a cabinet-configured scenario / Запуск сценария кабинета |
| `change_web_element` | device_id, element_id, state, value? | Toggle a custom web control / Переключение пользовательского элемента |
| `generate_data_archive` | device_id, hours | Create a data archive, returns archive_id / Создать архив данных, возвращает archive_id |
| `download_data_archive` | archive_id | Download the archive to `zont_archives/` / Скачать архив в `zont_archives/` |

---

## Typical call order / Типичный порядок вызовов

1. `get_devices` → obtain `device_id` / получить `device_id`.
2. `get_heating_circuits` → `circuit_id` and `mode_id` / идентификаторы контура и режимов.
3. `set_heating_mode` / `set_target_temperature` → the command / команда.
4. `get_device_state` → verify the result / проверить результат.

Configuration / Настройка:
1. `get_config` → current values and ids / текущие значения и идентификаторы.
2. `update_heating_circuit_settings` / `update_weather_curve` → the change / изменение.
3. The response contains the verified after-state / Ответ содержит подтверждённое состояние после записи.

Diagnostics / Диагностика:
1. `diagnose_heating` → find problems / найти проблемы.
2. `get_boiler_errors` → boiler fault details / уточнить ошибки котла.
3. `get_events` → the event journal / журнал событий.
4. `get_temperature_history` → dynamics / проанализировать динамику.
