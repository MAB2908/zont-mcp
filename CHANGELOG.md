# CHANGELOG / ЖУРНАЛ ИЗМЕНЕНИЙ

All notable changes are documented in English and Russian.
Все заметные изменения документируются на английском и русском языках.

## [Unreleased]

### Added / Добавлено

- **Read support for previous-generation thermostats (ZONT H-1 / H-1V, non-z3k).**
  Device, summary, diagnostics, boiler, sensor, circuit, history and energy tools
  now read the legacy device fields and the `thermostat_work` / `temperature`
  history types instead of returning empty z3k structures. `get_devices` reports
  `platform`. Verified on a live H-1V with a Protherm boiler over OpenTherm.
  / **Поддержка чтения для термостатов предыдущего поколения (ZONT H-1 / H-1V,
  не z3k).** Инструменты состояния, сводки, диагностики, котла, датчиков,
  контуров, истории и анализа теперь читают поля legacy-прибора и типы истории
  `thermostat_work` / `temperature` вместо пустых z3k-структур. `get_devices`
  показывает `platform`. Проверено на живом H-1V с котлом Protherm по OpenTherm.

### Changed / Изменено

- **z3k writes are refused for legacy thermostats** client-side
  (`UnsupportedDeviceError`): the cloud answers "ok" to z3k bodies these devices
  ignore, so a mode/config write would silently do nothing or the wrong thing.
  / **Запись z3k для legacy-термостатов отклоняется** на стороне клиента
  (`UnsupportedDeviceError`): облако отвечает «ok» на z3k-тела, которые такие
  приборы игнорируют, и запись молча не срабатывала бы.

## [1.3.2] — 2026-11-05

### Fixed / Исправлено

- **History: all tools switched to the correct delta-array decoder.**
  The correct `_decode_timeseries` (segments with absolute timestamps, negative
  deltas, absolute values) was declared but unused: `get_temperature_history`,
  `get_heating_circuit_history`, `get_radio_sensor_history` and
  `get_web_element_history` called a legacy decoder (divided values by 100 and
  summed them as increments). The legacy decoder is removed.
  `get_boiler_history` used its own delta-summing loop — now on the shared
  decoder too.
  / **История: все инструменты переведены на правильный декодер дельта-массивов.**
  Корректный `_decode_timeseries` (сегменты с абсолютными метками времени,
  отрицательные дельты, абсолютные значения) был объявлен, но не использовался:
  `get_temperature_history`, `get_heating_circuit_history`,
  `get_radio_sensor_history`, `get_web_element_history` вызывали устаревший
  декодер (делил значения на 100 и суммировал их как приращения). Устаревший
  декодер удалён. `get_boiler_history` использовал собственный цикл со
  сложением дельт — теперь тоже на едином декодере.
- **`get_energy_analysis`**: the `load_data` request used the wrong key `type`
  instead of `data_types` — the cloud returned no data; the custom divide-by-100
  decoder replaced with the shared one.
  / **`get_energy_analysis`**: запрос `load_data` отправлялся с неверным ключом
  `type` вместо `data_types` — облако не возвращало данных; собственный
  декодер с делением на 100 заменён на общий.
- **Configuration section names aligned with reality** (verified against a live
  device configuration): `thermometers` → `wired_temperature_sensors` (plus
  `analog_temperature_sensors` added), `radio_sensors` → `radiosensors`,
  `custom_controls` → `commands` + `web_elements`. Previously sensors and
  commands were "invisible".
  / **Имена разделов конфигурации приведены к реальным** (проверено по живой
  конфигурации прибора): `thermometers` → `wired_temperature_sensors` (заодно
  добавлен `analog_temperature_sensors`), `radio_sensors` → `radiosensors`,
  `custom_controls` → `commands` + `web_elements`. Ранее датчики и команды
  «не были видны».
- **`get_heating_circuits`**: the available-mode list was built from the
  non-existent circuit field `modes` (always empty). Modes are now derived from
  `heating_modes[].heating_zones[]` for the circuit; temperature is decoded from
  the g2dk encoding (2945 → 21.5 °C); special values — "off" and "per timetable".
  Ranges are the real `water_min_temperature`/`water_max_temperature` fields.
  / **`get_heating_circuits`**: список доступных режимов строился из
  несуществующего поля контура `modes` (всегда пусто). Теперь режимы
  определяются по `heating_modes[].heating_zones[]` для контура, температура
  декодируется из кодировки g2dk (2945 → 21,5 °C), особые значения — «выключен»
  и «по расписанию». Диапазоны — реальные поля
  `water_min_temperature`/`water_max_temperature`.
- **`pyproject.toml`**: the non-existent build backend
  `setuptools.backends.legacy:build` replaced with `setuptools.build_meta`.
  / **`pyproject.toml`**: сборочный бэкенд `setuptools.backends.legacy:build`
  (несуществующий) заменён на `setuptools.build_meta`.

### Added / Добавлено

- **Configuration backups before every write**: `_save_and_verify` and
  `update_weather_curve` save a snapshot of the previous config to
  `zont_config_backups/device_<id>_<datetime>.json`; the path is returned in the
  tool response (`backup_file`).
  / **Резервные копии конфигурации перед каждой записью**: `_save_and_verify` и
  `update_weather_curve` сохраняют снимок прежнего конфига в
  `zont_config_backups/device_<id>_<дата-время>.json`; путь возвращается в ответе
  инструмента (`backup_file`).
- **Secret masking in `get_config`**: the fields `password`, `usbpassword` and
  Wi-Fi passwords are replaced with `***` by default; the `reveal_secrets`
  parameter shows them. Previously device passwords reached the AI context in
  plain text.
  / **Сокрытие секретов в `get_config`**: поля `password`, `usbpassword` и пароли
  Wi-Fi по умолчанию заменяются на `***`; параметр `reveal_secrets` показывает
  их. Ранее пароли устройства попадали в контекст ИИ открытым текстом.
- **`devices` response cache** in the client (30 seconds, configurable via
  `ZONT_DEVICES_CACHE_TTL`): composite operations no longer download the full
  configuration on every tool call. Any write invalidates the cache.
  / **Кэш ответа `devices`** в клиенте (30 секунд, настраивается
  `ZONT_DEVICES_CACHE_TTL`): составные операции больше не качают полную
  конфигурацию на каждый вызов инструмента. Любая операция записи сбрасывает кэш.
- **Radio-sensor humidity** in `get_sensors` (field `humidity`).
  / **Влажность радиодатчиков** в `get_sensors` (поле `humidity`).
- **`get_radio_sensor_history`**: the real z3k_radio_sensor format revealed — a
  dict of named series per sensor (temperature, humidity, battery, dbm, flags),
  not a flat array; the old decoder crashed (`abs()` on a string).
  / **`get_radio_sensor_history`**: раскрыт реальный формат z3k_radio_sensor —
  словарь именованных серий на датчик (temperature, humidity, battery, dbm,
  flags), а не плоский массив; раньше декодер падал (`abs()` от строки).
- **Radio-sensor state in `get_sensors`**: z3k-state keys `temperature` and
  `battery` (not curr_temp/battery_voltage — those belong to wired sensors);
  the `sensor_ok` flag added.
  / **Состояние радиодатчиков в `get_sensors`**: ключи z3k-state `temperature`
  и `battery` (не curr_temp/battery_voltage — они относятся к проводным
  датчикам), добавлен признак `sensor_ok`.
- **Boiler state — from z3k-state by bus-adapter id** (`_extract_boiler`; keys
  `ot`: bt, cs, rml, ds, s; fault flags `status`). The io field
  `last-boiler-state` can be null even with a live adapter — unreliable;
  invented fields (flow_temp, water_pressure etc.) removed from
  `get_system_summary` and `diagnose_heating`.
  / **Состояние котла — из z3k-state по идентификатору адаптера шины**
  (`_extract_boiler`, ключи `ot`: bt, cs, rml, ds, s; флаги аварий `status`).
  Поле io `last-boiler-state` бывает null даже при живом адаптере — на него
  полагаться нельзя; выдуманные поля (flow_temp, water_pressure и проч.)
  удалены из `get_system_summary` и `diagnose_heating`.
- **Boiler faults in `get_boiler_errors`**: by adapter status flags
  (boiler_fail, no_boiler_connection, no_adapter_connection…) instead of the
  non-existent error_code/error_text.
  / **Аварии котла в `get_boiler_errors`**: по флагам статуса адаптера
  (boiler_fail, no_boiler_connection, no_adapter_connection…) вместо
  несуществующих error_code/error_text.
- **Circuit active mode — the `mode_id` field** (there is no active_mode_id in
  the state), plus `setpoint_temp` (calculated supply) and `target_sensor_id`.
  / **Активный режим контура — поле `mode_id`** (active_mode_id в состоянии
  нет), плюс `setpoint_temp` (расчётная подача) и `target_sensor_id`.
- **Connection and power — real io keys**: `connection-state`
  (connected_to_server, channel), `wifi-state.rssi`, `gsm-state.level`,
  `voltage`, `power-source` (signal_strength/power_voltage do not exist).
  / **Связь и питание — реальные ключи io**: `connection-state`
  (connected_to_server, channel), `wifi-state.rssi`, `gsm-state.level`,
  `voltage`, `power-source` (signal_strength/power_voltage не существуют).
- **Pressure in `diagnose_heating`** is taken from the "Давление" analog input
  (field `voltage`; circuit thresholds in bars) — previously a dead-code check.
  New checks: active mode lost after a controller reboot; radio sensor not
  responding (sensor_ok=false); regulated sensor deviating from the target via
  target_sensor_id.
  / **Давление в `diagnose_heating`** берётся из аналогового входа «Давление»
  (поле voltage, пороги — в барах) — прежде проверка была мёртвым кодом. Новые
  проверки: активный режим слетел после перезагрузки прибора; радиодатчик не
  отвечает (sensor_ok=false); отклонение регулируемого датчика от цели по
  target_sensor_id.
- **Permanent unit tests** (tests/test_core.py, standard unittest, 12
  scenarios): segment decoder, thinning, secret masking, g2dk encoding.
  Run: `.venv/Scripts/python.exe -m unittest discover tests`.
  / **Постоянные модульные тесты** (tests/test_core.py, стандартный unittest,
  12 сценариев): декодер сегментов, прореживание, сокрытие секретов, кодировка
  g2dk. Запуск: `.venv/Scripts/python.exe -m unittest discover tests`.
- **History thinning**: the `max_points` parameter (default 500, 0 — unlimited)
  in get_temperature_history, get_heating_circuit_history,
  get_radio_sensor_history, get_boiler_history, get_web_element_history;
  uniform thinning keeps the first and last points, marks `thinned: true`,
  compact output without indentation (a 24-hour response: 14 KB instead of a
  truncated 391 KB).
  / **Прореживание рядов истории**: параметр `max_points` (по умолчанию 500,
  0 — без ограничения) в get_temperature_history, get_heating_circuit_history,
  get_radio_sensor_history, get_boiler_history, get_web_element_history;
  равномерное прореживание сохраняет первую и последнюю точки, отметка
  `thinned: true`, компактный вывод без отступов (ответ за сутки: 14 КБ вместо
  усекавшихся 391 КБ).

## [1.3.1] — 2026-10-25

### Fixed / Исправлено

- **Configuration section writes — the real `save_z3k_config` mechanism.**
  Reverse analysis of the official web application showed that `update_device`
  applies ONLY scalar fields (name, note); it silently ignores z3k_config
  sections (circuits, modes, sensors, curves) with an "ok" response — the 1.3.0
  tools could not actually write a section. The client now sends
  `POST lk.zont-online.ru/api/save_z3k_config {"device_id", "config": …entire
  z3k_config…}` following the web-app cycle: read → modify → save whole →
  re-read and compare. Live verification on a BAXI Connect+ device: circuit
  rename and revert, no-op writes of hysteresis and the curve — every
  application confirmed by re-reading.
  / **Запись секций конфигурации — реальный механизм `save_z3k_config`.**
  Обратный анализ официального веб-приложения показал: `update_device` применяет
  ТОЛЬКО скалярные поля (имя, заметка); секции z3k_config (контуры, режимы,
  датчики, кривые) он молча игнорирует с ответом «ok» — инструменты 1.3.0 не
  могли записать секцию на самом деле. Теперь клиент отправляет
  `POST lk.zont-online.ru/api/save_z3k_config {"device_id", "config": …весь
  z3k_config…}` по циклу веб-приложения: прочитать → изменить → сохранить
  целиком → перечитать и сверить. Живая верификация на устройстве BAXI
  Connect+: переименование контура и возврат, холостые записи гистерезиса и
  кривой — все применения подтверждены перечитыванием.
- **`update_weather_curve` rewritten for the real storage.** Curves live in the
  `pzas` section (not `calibration_tables`); both axes are encoded as
  `round(10×t + 2730)` (example: +20 °C → 2930, −40 °C → 2330); the circuit
  binding is the `pza` field. New signature: `device_id, circuit_id, points,
  curve_id?, name?` in °C. Creating new curves is not supported (ids are
  server-assigned) — only editing existing ones.
  / **`update_weather_curve` переписан под реальное хранилище.** Кривые лежат в
  разделе `pzas` (не `calibration_tables`), обе оси кодируются формулой
  `round(10×t + 2730)` (пример: +20 °C → 2930, −40 °C → 2330); привязка к
  контуру — поле `pza`. Новая сигнатура: `device_id, circuit_id, points,
  curve_id?, name?` в °C. Создание новых кривых не поддерживается
  (идентификаторы назначает сервер) — только изменение существующих.
- `update_device_settings` (client and tool) — documentation aligned with
  reality: scalar fields only; sections go through the dedicated tools.
  / `update_device_settings` (клиент и инструмент) — документация приведена в
  соответствие с реальностью: только скалярные поля; секции — через
  специализированные инструменты.

### Security / Безопасность

- `save_z3k_config` bodies contain device secrets (password, usbpassword,
  wifi_settings): transmitted only to the ZONT server over HTTPS; logs contain
  section names only, never values.
  / Тела `save_z3k_config` содержат секреты устройства (password, usbpassword,
  wifi_settings): пересылаются только на сервер ZONT по HTTPS; в журналы
  выводятся лишь имена разделов, не значения.

## [1.3.0] — 2026-10-25

### Added / Добавлено

- **Device settings writes (web-cabinet level).** The working mechanism found
  and verified: endpoint `lk.zont-online.ru/api/update_device`, flat body,
  sections as "id → fields" maps. New tool group (6):
  `get_config`, `update_heating_circuit_settings`,
  `update_heating_mode_settings`, `update_sensor_settings`,
  `update_weather_curve`, `set_device_name`. Every write tool verifies the
  change by re-reading the configuration.
  / **Запись настроек устройства (уровень веб-кабинета).** Найден и проверен
  рабочий механизм: узел `lk.zont-online.ru/api/update_device`, плоское тело,
  секции картами «идентификатор → поля». Новая группа инструментов (6):
  `get_config`, `update_heating_circuit_settings`,
  `update_heating_mode_settings`, `update_sensor_settings`,
  `update_weather_curve`, `set_device_name`. Каждый инструмент записи проверяет
  применение перечитыванием конфигурации.
- New tool group (7) "Commands & archives":
  `set_temporary_heating_mode` / `reset_temporary_heating_mode` — temporary
  mode with auto-revert (`SelectHeatingModeTemporary` /
  `ResetHeatingModeTemporary`); `run_scenario` (`RunScenario`);
  `change_web_element` (`ChangeWebElementState`);
  `generate_data_archive` / `download_data_archive` (methods `generate_archive`
  / `download_generated_archive`), files saved to `zont_archives/`.
  / Новая группа инструментов (7) «Команды и архивы»: `set_temporary_heating_mode`
  / `reset_temporary_heating_mode` — временный режим на срок с автовозвратом;
  `run_scenario` — запуск сценариев; `change_web_element` — пользовательские
  элементы управления; `generate_data_archive` / `download_data_archive` —
  архивы данных, файлы сохраняются в `zont_archives/`.
- Client: request rate limiting (at most 1 per second — the API limit).
  / Клиент: ограничение частоты запросов (не более 1 в секунду — лимит API).
- Documentation: `CAPABILITIES.md` (full capability overview, the dictionary of
  all 25 z3k commands with statuses), `SECURITY.md` (secret-handling rules).
  / Документация: `CAPABILITIES.md` (полный обзор возможностей, словарь всех 25
  команд z3k со статусами), `SECURITY.md` (правила работы с секретами).

### Fixed / Исправлено

- **History decoder** (`_decode_timeseries`): segment absolute timestamps and
  negative deltas handled correctly; previously timestamps ran into the future
  ("year 2083") due to delta addition and ignored reset markers.
  / **Декодер истории** (`_decode_timeseries`): сегментные абсолютные метки
  времени и отрицательные дельты обрабатываются правильно; ранее метки времени
  уходили в будущее («2083 год») из-за прибавления дельты и игнорирования
  меток-сбросов.
- `send_z3k_command`: the `command_args` key is always sent (even `null`) —
  previously `RunScenario`/`ResetHeatingModeTemporary` were rejected by the
  server ("Missing argument 'command_args'").
  / `send_z3k_command`: ключ `command_args` отправляется всегда (даже `null`) —
  ранее команды `RunScenario`/`ResetHeatingModeTemporary` отклонялись сервером
  («Missing argument 'command_args'»).
- `update_device_settings`: endpoint moved to the cabinet node
  `lk.zont-online.ru`, body flattened — previously requests to
  `my.zont.online` were silently ignored.
  / `update_device_settings`: адрес переведён на узел кабинета
  `lk.zont-online.ru`, тело стало плоским — ранее запросы на `my.zont.online`
  молча игнорировались.

### Changed / Изменено

- The tool count reached 38 (7 groups). Dangerous firmware commands (restart,
  object deletion, SMS/calls, radio pairing, service tests) deliberately not
  included — see `CAPABILITIES.md`.
  / Инструментов стало 38 (7 групп). Опасные команды прошивки (перезагрузка,
  удаление объектов, СМС/звонки, привязка радиооборудования, сервисные тесты)
  намеренно не включены — см. `CAPABILITIES.md`.

### Verified / Проверено

- Live verification on a BAXI Connect+ device: device rename with revert
  (write applied and confirmed), no-op circuit-settings write, temporary
  "Comfort" mode for 1 minute with cancel, archive generation and download
  (119 KB), decoder — on real arrays.
  / Живая верификация на устройстве BAXI Connect+: переименование устройства с
  возвратом (запись применена и подтверждена), холостая запись настроек
  контура, временный режим «Комфорт» на 1 минуту с отменой, генерация и
  скачивание архива (119 КБ), декодер — на реальных массивах.

---

## [1.2.1] — 2026-10-25

### Fixed / Исправлено

- **All control tools started working.** Previously all five heating commands
  (`set_heating_mode`, `set_heating_mode_all`, `set_target_temperature`,
  `set_dhw_temperature`, `update_mode_temperatures`) sent requests in the
  legacy nested format `{"command": {"type": ...}}`, which the ZONT server
  rejected with "Missing argument 'command_name'" — control via MCP was fully
  non-functional.
  / **Все управляющие инструменты заработали.** Ранее все пять команд отопления
  отправляли запросы в устаревшем вложенном формате
  `{"command": {"type": ...}}`, который сервер ZONT отклонял ответом «Missing
  argument 'command_name'» — управление через MCP было полностью
  неработоспособно.
- `send_z3k_command` switched to the real wire format (verified on a live
  device): `{"device_id", "command_name", "object_id", "command_args",
  "is_guaranteed"}` — all fields at the top level of the request body.
  / `send_z3k_command` переведён на реальный формат провода (проверено на живом
  устройстве): `{"device_id", "command_name", "object_id", "command_args",
  "is_guaranteed"}` — все поля на верхнем уровне тела запроса.
- Command names replaced with the ones the z3k firmware actually executes
  (extracted from the official web application code lk.zont-online.ru):
  `set_heating_mode` → `SelectHeatingModeForCircuit`
  (`command_args: {"mode_id": ...}`); `set_heating_mode_all` →
  `SelectHeatingMode` (`object_id = mode_id`, `command_args: {"state": 1}`);
  `set_target_temperature` → `TargetTemperature` (`command_args: {"value": ...}`).
  The old names were accepted by the server with `{"ok": true}` but silently
  ignored by the device — fictitious names are no longer used.
  / Имена команд заменены на действительно исполняемые прошивкой z3k (извлечены
  из кода официального веб-приложения lk.zont-online.ru):
  `set_heating_mode` → `SelectHeatingModeForCircuit`; `set_heating_mode_all` →
  `SelectHeatingMode`; `set_target_temperature` → `TargetTemperature`. Прежние
  имена сервер принимал с `{"ok": true}`, но устройство молча игнорировало —
  фиктивных имён больше не используем.

### Changed / Изменено

- `set_dhw_temperature` and `update_mode_temperatures` honestly report the
  lack of support: the corresponding commands do not exist in the current z3k
  protocol (the official web app does not send them). Previously they sent
  fictitious commands that were never executed.
  / `set_dhw_temperature` и `update_mode_temperatures` честно сообщают об
  отсутствии поддержки: соответствующих команд в текущем протоколе z3k нет
  (официальное веб-приложение их не отправляет). Ранее они отправляли фиктивные
  команды, которые никогда не исполнялись.

### Verified / Проверено

- End-to-end test through the MCP server: `set_target_temperature`
  21.5 → 22.0 → 21.5 °C applied by the device and reverted;
  `set_heating_mode` (already-active "Comfort" mode) accepted; the not-
  supported tools return explanations. Journal and device state unchanged
  otherwise.
  / Сквозной тест через MCP-сервер: `set_target_temperature` 21,5 → 22,0 →
  21,5 °C применён устройством и возвращён к исходному значению;
  `set_heating_mode` (уже активный режим «Комфорт») принят; отказные
  инструменты возвращают пояснения. Журнал и состояние устройства без
  посторонних изменений.

---

## [1.2.0] — 2026-03-25

### Added / Добавлено

- `get_boiler_history` — boiler OpenTherm telemetry history. Returns the series
  `bt` (boiler water temperature), `cs` (supply setpoint), `rml` (burner
  modulation), `ds` (DHW setpoint), `s` (burner status). Source: research of
  the `z3k_boiler_adapter` format based on
  [defanator/zont_api](https://github.com/defanator/zont_api).
  / `get_boiler_history` — история телеметрии котла по цифровой шине OpenTherm.
  Возвращает ряды `bt` (температура теплоносителя), `cs` (уставка подачи),
  `rml` (модуляция горелки), `ds` (уставка ГВС), `s` (статус горелки).
  Источник: исследование формата `z3k_boiler_adapter` на основе
  [defanator/zont_api](https://github.com/defanator/zont_api).
- `get_device_state` now returns the `boiler_adapter` field with the current
  boiler-adapter parameters from `z3k-state`.
  / `get_device_state` теперь возвращает поле `boiler_adapter` с текущими
  параметрами адаптера котла из `z3k-state`.

### Fixed / Исправлено

- `get_heating_circuit_history` and `get_radio_sensor_history`: parser fixed —
  the data is returned as a dict of time series, not a flat array.
  / `get_heating_circuit_history` и `get_radio_sensor_history`: исправлен
  парсер — данные возвращаются как словарь временных рядов, а не плоский
  массив.
- `_decode_timeseries`: Delta-time Array values are absolute, not deltas and
  not multiplied by 100. Renamed from `_decode_delta_array`.
  / `_decode_timeseries`: значения в Delta-time Array абсолютные, не дельты и
  не умножены на 100. Переименована из `_decode_delta_array`.
- `zont_client.py`: the response `{"ok": false, "error": 0}` is handled
  correctly as "no data" instead of raising an exception.
  / `zont_client.py`: ответ `{"ok": false, "error": 0}` корректно
  обрабатывается как «нет данных», а не выбрасывает исключение.
- `load_data`: the request field renamed from `type` to `data_types` (array of
  strings) per the official ZONT API documentation.
  / `load_data`: поле запроса переименовано из `type` в `data_types` (массив
  строк) согласно официальной документации ZONT API.

---

## [1.0.0] — 2026-03-24

First public release. / Первый публичный релиз.

### Added / Добавлено

**Group 1. Devices & state / Устройства и состояние**
- `get_devices` — device list with configuration / список устройств с
  конфигурацией
- `get_device_state` — current device state / текущее состояние устройства
- `get_heating_circuits` — heating circuits with modes / контуры отопления с
  режимами
- `get_boiler_errors` — boiler errors and faults / ошибки и аварии котла
- `get_sensors` — all sensors with readings / все датчики с показаниями

**Group 2. Heating control / Управление отоплением**
- `set_heating_mode` — mode in a specific circuit / режим в конкретном контуре
- `set_heating_mode_all` — mode in all circuits / режим во всех контурах
- `set_target_temperature` — temporary temperature correction / временная
  коррекция температуры
- `set_dhw_temperature` — DHW temperature / температура горячего
  водоснабжения
- `update_mode_temperatures` — mode temperature change / изменение температуры
  режима
- `update_device_settings` — settings (legacy models) / настройки (для старых
  моделей)

**Group 3. I/O & security / Входы/выходы и охрана**
- `set_relay` — relay control / управление реле
- `set_io_port_value` — arbitrary I/O port / произвольный вход/выход
- `send_custom_command` — custom command / пользовательская команда
- `get_custom_controls` — control list / список элементов управления
- `get_guard_zones` — guard zones / охранные зоны
- `set_guard_zone` — arm/disarm a zone / охрана зоны вкл/выкл

**Group 4. History & events / История и события**
- `get_temperature_history` — sensor temperature history / история температур
  датчиков
- `get_heating_circuit_history` — circuit state history / история состояний
  контура
- `get_radio_sensor_history` — radio sensor history / история радиодатчика
- `get_events` — event journal / журнал событий
- `get_web_element_history` — control state history / история элемента
  управления

**Group 5. Analytics / Аналитика**
- `get_system_summary` — full system snapshot / полный снимок системы
- `diagnose_heating` — diagnostics with recommendations / диагностика с
  рекомендациями
- `get_energy_analysis` — period temperature analysis / анализ температур за
  период
- `get_boiler_history` — boiler telemetry history (OpenTherm) / история
  телеметрии котла (OpenTherm)
