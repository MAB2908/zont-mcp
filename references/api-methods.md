# ZONT API — Справочник методов
# Базовый адрес: https://my.zont.online/api/
# Документация: https://zont-online.ru/api/docs/

---

## Авторизация

Все запросы — POST на `https://my.zont.online/api/<метод>`.

Обязательные заголовки:
- `Content-Type: application/json`
- `X-ZONT-Client: <email>` — адрес электронной почты разработчика

Авторизация (один из вариантов):
- `X-ZONT-Token: <token>` — предпочтительный способ
- `Authorization: Basic <base64(login:password)>` — только для get_authtoken

---

## Методы

### get_authtoken
Получить токен авторизации.
- Метод: POST
- Авторизация: Basic Auth
- Тело: `{}`
- Ответ: `{"ok": true, "token": "..."}`

---

### devices
Получить список устройств с конфигурацией.
- Метод: POST
- Тело: `{"load_io": true}` — включить текущие состояния входов/выходов
- Ответ: `{"ok": true, "devices": [...]}`

Ключевые поля устройства:
- `id` — идентификатор устройства
- `name` — название
- `is_active` — устройство на связи
- `device_type.code` — код типа (T102=H-2, и т.д.)
- `capabilities` — массив возможностей
- `z3k_config` — конфигурация z3k-устройств (контуры, датчики, охрана)
- `io` — текущие состояния (только при load_io=true)
  - `io["z3k-state"]` — состояния всех объектов по ID
  - `io["last-boiler-state"]` — состояние котла по цифровой шине
  - `io["signal_strength"]` — уровень сигнала
  - `io["power_voltage"]` — напряжение питания

---

### send_z3k_command
Отправить команду z3k-контроллеру.
- Метод: POST
- Тело:
  ```json
  {
    "device_id": 12345,
    "command": {"type": "...", ...},
    "is_guaranteed": true
  }
  ```
- Ответ: `{"ok": true}`

Типы команд:
| type | Параметры | Описание |
|------|-----------|----------|
| `update_heating_mode` | `object_id`, `mode` | Сменить режим в контуре |
| `update_heating_mode_all` | `mode` | Сменить режим во всех контурах |
| `update_target_temp` | `object_id`, `target_temp` | Временная коррекция температуры |
| `update_dhw_target_temp` | `object_id`, `target_temp` | Температура ГВС |
| `update_mode_target_temp` | `object_id`, `mode_id`, `target_temp` | Изменить температуру режима |

`is_guaranteed=true` — сервер повторяет доставку до подтверждения устройством.

---

### set_io_port
Установить значение входа/выхода.
- Метод: POST
- Тело:
  ```json
  {
    "device_id": 12345,
    "portname": "relay1",
    "type": "bool",
    "value": true
  }
  ```
- Типы портов: `bool`, `temperature`, `auto-ignition`

---

### send_command
Отправить пользовательскую команду (custom_controls).
- Метод: POST
- Тело: `{"device_id": 12345, "command_id": 678}`
- Ответ: `{"ok": true}` — независимо от результата доставки

---

### set_guard
Управление охранной зоной.
- Метод: POST
- Тело: `{"device_id": 12345, "zone_id": 1, "enable": true}`

---

### update_device_settings
Обновить настройки устройства (старые модели).
- Метод: POST
- Тело: `{"device_id": 12345, "settings": {...}}`
- Пример для H-1/H-2: `{"thermostat": {"comfort_temp": 22, "economy_temp": 18}}`

---

### load_data
Загрузить историю данных.
- Метод: POST
- Тело:
  ```json
  {
    "requests": [
      {
        "device_id": 12345,
        "type": "z3k_temperature",
        "mintime": 1700000000,
        "maxtime": 1700086400
      }
    ]
  }
  ```
- Типы данных:
  - `z3k_temperature` — история температур датчиков
  - `z3k_radio_sensor` — история радиодатчиков
  - `z3k_heating_circuit` — история состояний контуров
  - `z3k_web_element` — история пользовательских кнопок

Формат ответа — Delta-time Array:
`[[base_timestamp, base_value*100], [delta_ts, delta_val*100], ...]`
Все значения температур хранятся умноженными на 100.

---

### get_events
Получить журнал событий.
- Метод: POST
- Тело:
  ```json
  {
    "device_id": 12345,
    "mintime": 1700000000,
    "maxtime": 1700086400,
    "only": ["boiler_error", "mode_change"]
  }
  ```
- Параметры `only` / `except` — фильтрация по типам событий.

---

### path
Получить GPS-трек (для автомобильных устройств).
- Метод: POST
- Тело: `{"device_id": 12345, "mintime": ..., "maxtime": ...}`

---

## Коды ошибок HTTP

| Код | Значение |
|-----|----------|
| 200 | Успех |
| 403 | Доступ запрещён (токен отозван — получить новый через get_authtoken) |
| 400 | Неверный запрос |
| 500 | Внутренняя ошибка сервера |

---

## Ограничения

- Частота запросов: не более 1 запроса в секунду.
- История событий: 3 месяца на бесплатном тарифе, весь период на платном.
- Доставка команд: `is_guaranteed=false` — однократная попытка; `true` — повторы до подтверждения.
- send_command (пользовательские): только если устройство на связи в момент запроса.
