# zont-mcp

**[English README](README.md)**

Локальный MCP-сервер, дающий ИИ-ассистентам управление системой отопления ZONT (контроллеры BAXI Connect+ и совместимые) естественным языком: чтение состояния, смена режимов, телеметрия котла, диагностика и запись настроек.

## Демонстрация

Диалог после подключения сервера к любому MCP-клиенту (Claude, Cursor, VS Code, …):

```
Вы:      Есть ли сейчас ошибки котла? Если есть — что делать?
Ассистент: (вызывает get_boiler_errors)
          Активных аварий нет. Флаги неисправностей: нет.
          Телеметрия: подача 54,2 °C, уставка 55 °C, модуляция 34 %, статус: ch, flame.

Вы:      Дома холодно. Проведи диагностику.
Ассистент: (вызывает diagnose_heating)
          Статус: предупреждение. У контура «Контур котла» не выбран активный
          режим — слетел после перезагрузки контроллера. Исправить: включить режим.
          (вызывает set_heating_mode, затем get_device_state для проверки)
          Готово — режим «Комфорт» активен, целевая 21,5 °C.
```

Как это устроено:

```
┌──────────────┐    MCP (stdio)   ┌──────────┐    HTTPS    ┌──────────────────┐
│ ИИ-ассистент  │ ◄───────────────► │ zont-mcp │ ──────────► │  облако ZONT API │
└──────────────┘                   └──────────┘             └────────┬─────────┘
                                                                      │
                                                            ┌─────────▼────────┐
                                                            │ контроллер ZONT   │
                                                            │ + котёл (по шине) │
                                                            └──────────────────┘
```

Сервер работает локально, не открывает сетевых портов и обращается ровно к двум
официальным узлам ZONT по HTTPS (`my.zont.online/api` и `lk.zont-online.ru/api`).

## Быстрый старт

Требования: Python 3.11+, аккаунт ZONT (zont-online.ru) с зарегистрированным
устройством, любой MCP-совместимый клиент.

```bash
pip install zont-mcp        # из PyPI (каталог пакетов Python)
# — или из исходников —
git clone https://github.com/MAB2908/zont-mcp.git && cd zont-mcp
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .
```

Получение токена: задайте `ZONT_LOGIN` + `ZONT_PASSWORD`, запустите `zont-mcp`
один раз — токен будет выведен в stderr; дальше оставьте только токен.

Добавьте в MCP-клиент (показан Claude Desktop `claude_desktop_config.json`; Cursor,
VS Code и другие используют те же поля — все фрагменты: [docs/setup.ru.md](docs/setup.ru.md)):

```json
{
  "mcpServers": {
    "zont": {
      "command": "zont-mcp",
      "env": {
        "ZONT_CLIENT_EMAIL": "your@email.com",
        "ZONT_TOKEN": "your_token"
      }
    }
  }
}
```

Спросите у ассистента:

```
Покажи список моих устройств ZONT.
```

Учётные данные хранятся только в переменных окружения / локальном файле `.env` —
никогда в коде. Полное руководство по установке и настройке:
[docs/setup.ru.md](docs/setup.ru.md) ([English](docs/setup.md)).

## Возможности

- **38 инструментов в 7 группах**: состояние устройств, управление отоплением, входы/выходы и охрана, история, аналитика, настройка, команды и архивы
- **Телеметрия котла по OpenTherm** — температура подачи, уставка, модуляция горелки, флаги статуса
- **Диагностика с рекомендациями** — известные признаки отказов: потеря связи по шине, слетевший после перезагрузки режим, низкое давление, замолчавшие радиодатчики
- **Запись настроек уровня веб-кабинета** — контуры, режимы, датчики, погодозависимая кривая; каждая запись резервируется и проверяется перечитыванием
- **Работает с любым MCP-клиентом** — Claude Desktop, Claude Code, Cursor, VS Code, ZCode
- **Безопасность по построению** — опасные команды прошивки (перезагрузка, удаление, СМС/звонки) намеренно исключены; пароли устройства маскируются в ответах

## Сравнение

Ближайший аналог — [`defanator/zont_api`](https://github.com/defanator/zont_api),
Python-библиотека для ZONT API. `zont-mcp` использовал её как источник знаний о
формате данных `z3k_boiler_adapter`.

| Аспект | defanator/zont_api | zont-mcp |
|--------|--------------------|----------|
| Назначение | Python-библиотека для разработчиков | MCP-сервер для ИИ-ассистентов |
| Интерфейс | `import zont_api` в коде | Естественный язык через любой MCP-клиент |
| Управление котлом | Нет | Да — режимы, температуры, реле |
| Запись настроек | Нет | Да — контуры, режимы, датчики, кривая |
| История радиодатчиков | Нет | Да |
| Диагностика и аналитика | Нет | Да |
| Журнал событий | Нет | Да |
| Prometheus-экспортер / CSV | Да | Нет |
| Тесты | pytest, tox, CI | unittest + GitHub Actions |

Выбирайте `zont-mcp`, если хотите **разговаривать** с системой отопления;
`zont_api` — если пишете своё ПО против API на Python.

## Документация и дополнительные примеры

| Документ | Назначение |
|----------|------------|
| [docs/setup.ru.md](docs/setup.ru.md) | Полное руководство: токен, все MCP-клиенты, поиск неисправностей ([English](docs/setup.md)) |
| [AGENTS.ru.md](AGENTS.ru.md) | Правила работы для ИИ-агентов (русский + [английский](AGENTS.md)) |
| [CAPABILITIES.ru.md](CAPABILITIES.ru.md) | Всё, что сервер умеет и не умеет; словарь команд z3k |
| [examples/heating-check/](examples/heating-check/) | Пример: полный диагностический сеанс |
| [examples/vacation-mode/](examples/vacation-mode/) | Пример: сценарий «уезжаю на неделю» |
| [examples/python-client/](examples/python-client/) | Пример: прямой доступ к API-клиенту из Python |
| [CHANGELOG.md](CHANGELOG.md) | История версий (английский + русский) |
| [SECURITY.md](SECURITY.md) | Обращение с учётными данными, сообщения об уязвимостях |

## Значки

[![PyPI](https://img.shields.io/pypi/v/zont-mcp)](https://pypi.org/project/zont-mcp/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Tests](https://github.com/MAB2908/zont-mcp/actions/workflows/tests.yml/badge.svg)](https://github.com/MAB2908/zont-mcp/actions/workflows/tests.yml)
[![MCP](https://img.shields.io/badge/MCP-compatible-green.svg)](https://modelcontextprotocol.io)

## Участие в разработке

См. [CONTRIBUTING.md](CONTRIBUTING.md) — как развернуть проект, запускать тесты и
отправлять изменения. Простые задачи для первого вклада помечены
[`good first issue`](https://github.com/MAB2908/zont-mcp/labels/good%20first%20issue).

## Лицензия

MIT — см. [LICENSE](LICENSE). Это независимый проект, не связанный с ZONT и
«Микро Лайн»; используется только официальный публичный API ZONT.
