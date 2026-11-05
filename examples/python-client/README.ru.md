# Пример: прямой доступ к API ZONT из Python

**[English version](README.md)**

Использование самого класса клиента — без MCP-сервера и ИИ — для скриптов,
экспорта и интеграций. Пример выводит краткую сводку системы отопления.

## Шаги

```bash
# 1. Установите пакет (в любом месте)
pip install zont-mcp            # или: pip install -e /путь/к/zont-mcp

# 2. Задайте учётные данные
export ZONT_CLIENT_EMAIL=your@email.com    # Windows: set ZONT_CLIENT_EMAIL=...
export ZONT_TOKEN=your_token

# 3. Запуск
python check_heating.py          # необязательный аргумент: device_id
```

## Ожидаемый вывод

```
Device: Home (id 100000)
Firmware: 678

Sensors:
  Hall: 21.4 °C
  Street (radio): -2.1 °C, battery 2.9 V, ok=True

Circuits:
  Boiler circuit: mode Comfort, target 21.5 °C, setpoint 55 °C

Boiler:
  Boiler adapter (BAXI): flow 54.2 °C, setpoint 55 °C, modulation 34 %
  flags: ['ch', 'flame'], faults: none
```

## Что изучить дальше

- Методы `ZontClient` соответствуют API ZONT: `get_devices`, `load_data`,
  `send_z3k_command`, `save_z3k_config`, `get_events`, …
- Клиент автоматически соблюдает лимит API — не более одного запроса в секунду.
- Справочник методов: [references/api-methods.md](../../references/api-methods.md)
