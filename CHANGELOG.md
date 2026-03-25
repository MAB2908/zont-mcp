# CHANGELOG

## [1.0.0] — 2026-03-24

Первый публичный релиз.

### Добавлено

**Группа 1. Устройства и состояние**
- `get_devices` — список устройств с конфигурацией
- `get_device_state` — текущее состояние устройства
- `get_heating_circuits` — контуры отопления с режимами
- `get_boiler_errors` — ошибки и аварии котла
- `get_sensors` — все датчики с показаниями

**Группа 2. Управление отоплением**
- `set_heating_mode` — режим в конкретном контуре
- `set_heating_mode_all` — режим во всех контурах
- `set_target_temperature` — временная коррекция температуры
- `set_dhw_temperature` — температура горячего водоснабжения
- `update_mode_temperatures` — изменение температуры режима
- `update_device_settings` — настройки (для старых моделей)

**Группа 3. Управление входами/выходами и охраной**
- `set_relay` — управление реле
- `set_io_port_value` — произвольный вход/выход
- `send_custom_command` — пользовательская команда
- `get_custom_controls` — список элементов управления
- `get_guard_zones` — охранные зоны
- `set_guard_zone` — охрана зоны вкл/выкл

**Группа 4. История и события**
- `get_temperature_history` — история температур
- `get_heating_circuit_history` — история контура
- `get_radio_sensor_history` — история радиодатчика
- `get_events` — журнал событий
- `get_web_element_history` — история элемента управления

**Группа 5. Аналитика и диагностика**
- `get_system_summary` — полный снимок системы
- `diagnose_heating` — диагностика с рекомендациями
- `get_energy_analysis` — анализ температур за период
