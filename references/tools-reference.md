# ZONT MCP — Справочник инструментов

Полный список инструментов MCP-сервера по группам.

---

## Группа 1. Устройства и состояние

| Инструмент | Описание |
|---|---|
| `get_devices` | Список всех устройств в аккаунте с конфигурацией |
| `get_device_state` | Полное текущее состояние: датчики, контуры, котёл |
| `get_heating_circuits` | Контуры отопления с режимами и температурами |
| `get_boiler_errors` | Ошибки и аварии котла |
| `get_sensors` | Все датчики (термометры, радиодатчики, аналоговые входы) |

---

## Группа 2. Управление отоплением

| Инструмент | Параметры | Описание |
|---|---|---|
| `set_heating_mode` | device_id, circuit_id, mode_id | Режим в конкретном контуре |
| `set_heating_mode_all` | device_id, mode_id | Режим во всех контурах |
| `set_target_temperature` | device_id, circuit_id, target_temp | Временная коррекция температуры |
| `set_dhw_temperature` | device_id, circuit_id, target_temp | Температура ГВС |
| `update_mode_temperatures` | device_id, circuit_id, mode_id, target_temp | Изменить температуру режима |
| `update_device_settings` | device_id, settings | Настройки (для старых моделей) |

---

## Группа 3. Управление входами/выходами и охраной

| Инструмент | Параметры | Описание |
|---|---|---|
| `set_relay` | device_id, portname, enabled | Управление реле |
| `set_io_port_value` | device_id, portname, port_type, value | Произвольный вход/выход |
| `send_custom_command` | device_id, command_id | Пользовательская команда |
| `get_custom_controls` | device_id | Список элементов управления |
| `get_guard_zones` | device_id | Охранные зоны и их состояние |
| `set_guard_zone` | device_id, zone_id, enable | Охрана зоны вкл/выкл |

---

## Группа 4. История и события

| Инструмент | Параметры | Описание |
|---|---|---|
| `get_temperature_history` | device_id, hours, sensor_ids | История температур |
| `get_heating_circuit_history` | device_id, circuit_id, hours | История контура |
| `get_radio_sensor_history` | device_id, sensor_id, hours | История радиодатчика |
| `get_events` | device_id, hours, event_types | Журнал событий |
| `get_web_element_history` | device_id, element_id, hours | История элемента управления |

---

## Группа 5. Аналитика и диагностика

| Инструмент | Параметры | Описание |
|---|---|---|
| `get_system_summary` | device_id | Полный снимок системы |
| `diagnose_heating` | device_id | Диагностика: проблемы и рекомендации |
| `get_energy_analysis` | device_id, hours | Анализ температур за период |

---

## Типичный порядок вызовов

1. `get_devices` → получить device_id.
2. `get_heating_circuits` → получить circuit_id и mode_id.
3. `set_heating_mode` / `set_target_temperature` → выполнить команду.
4. `get_device_state` → проверить результат.

Для диагностики:
1. `diagnose_heating` → найти проблемы.
2. `get_boiler_errors` → уточнить ошибки котла.
3. `get_events` → посмотреть журнал событий.
4. `get_temperature_history` → проанализировать динамику.
