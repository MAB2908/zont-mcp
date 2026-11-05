# Руководство по установке и настройке

**[English](setup.md)**

Подробности быстрого старта из [README](../README.ru.md): получение токена, все
переменные, готовые фрагменты для каждого MCP-клиента и поиск неисправностей.

## Требования

- Python 3.11 или новее
- Аккаунт ZONT (zont-online.ru) с зарегистрированным устройством
- Любой MCP-совместимый клиент (Claude Desktop, Claude Code, Cursor, VS Code, ZCode, …)

## Установка

Из PyPI (Python Package Index — центральный каталог пакетов Python):

```bash
pip install zont-mcp
```

Из исходников:

```bash
git clone https://github.com/MAB2908/zont-mcp.git
cd zont-mcp
python -m venv .venv
source .venv/bin/activate        # Linux / macOS; Windows: .venv\Scripts\activate
pip install -e .
```

Оба способа устанавливают консольную команду `zont-mcp`; `python src/server.py`
равноценен при запуске из каталога исходников.

## Переменные окружения

Учётные данные берутся **только** из переменных окружения или файла `.env` в корне
проекта (шаблон: `.env.example`; файл исключён из репозитория).

| Переменная | Значение |
|------------|----------|
| `ZONT_CLIENT_EMAIL` | электронная почта аккаунта ZONT — **обязательна** |
| `ZONT_TOKEN` | постоянный токен API — предпочтительно |
| `ZONT_LOGIN` / `ZONT_PASSWORD` | только для первичного получения токена |
| `ZONT_DEVICES_CACHE_TTL` | необязательная: время кэша списка устройств, секунды (по умолчанию 30) |

```env
ZONT_CLIENT_EMAIL=your@email.com
ZONT_TOKEN=
ZONT_LOGIN=
ZONT_PASSWORD=
```

**Получение токена:**

1. Укажите `ZONT_LOGIN` и `ZONT_PASSWORD`, оставьте `ZONT_TOKEN` пустым.
2. Запустите сервер один раз — токен будет выведен в stderr.
3. Скопируйте его в `ZONT_TOKEN`; логин и пароль можно убрать.

Токен можно отозвать в любой момент в веб-кабинете ZONT.

## Подключение MCP-клиента

Любому клиенту нужны одни и те же три вещи: команда запуска и две переменные —
`ZONT_CLIENT_EMAIL` и `ZONT_TOKEN`. `<ПУТЬ>` ниже — папка с проектом.

### Claude Desktop — Windows

Путь к конфигурации при установке из Microsoft Store (MSIX) — обратите внимание
на виртуализированный путь:

```
%LOCALAPPDATA%\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Roaming\Claude\claude_desktop_config.json
```

```json
{
  "mcpServers": {
    "zont": {
      "command": "C:\\ПУТЬ\\zont-mcp\\.venv\\Scripts\\python.exe",
      "args": ["C:\\ПУТЬ\\zont-mcp\\src\\server.py"],
      "env": {
        "ZONT_CLIENT_EMAIL": "your@email.com",
        "ZONT_TOKEN": "your_token"
      }
    }
  }
}
```

### Claude Desktop — macOS / Linux

`~/Library/Application Support/Claude/claude_desktop_config.json`
(macOS) или `~/.config/claude/claude_desktop_config.json` (Linux):

```json
{
  "mcpServers": {
    "zont": {
      "command": "/ПУТЬ/zont-mcp/.venv/bin/python",
      "args": ["/ПУТЬ/zont-mcp/src/server.py"],
      "env": {
        "ZONT_CLIENT_EMAIL": "your@email.com",
        "ZONT_TOKEN": "your_token"
      }
    }
  }
}
```

### Claude Code

```bash
claude mcp add zont --env ZONT_CLIENT_EMAIL=your@email.com --env ZONT_TOKEN=your_token -- /ПУТЬ/zont-mcp/.venv/bin/python /ПУТЬ/zont-mcp/src/server.py
```

### Cursor

`~/.cursor/mcp.json` (или `.cursor/mcp.json` в проекте):

```json
{
  "mcpServers": {
    "zont": {
      "command": "/ПУТЬ/zont-mcp/.venv/bin/python",
      "args": ["/ПУТЬ/zont-mcp/src/server.py"],
      "env": {
        "ZONT_CLIENT_EMAIL": "your@email.com",
        "ZONT_TOKEN": "your_token"
      }
    }
  }
}
```

### VS Code и другие клиенты stdio

Сервер — стандартный stdio MCP-сервер. Если клиент запрашивает только команду,
укажите путь к интерпретатору и скрипту, как в примерах выше; если поддерживается
поле `env` — передайте туда две переменные. При установленном пакете
(`pip install zont-mcp` или `pip install -e .`) можно указать командой саму точку
входа `zont-mcp` — тогда файл `.env` в корне проекта подхватится автоматически.

## Проверка

Спросите у ассистента:

```
Покажи список моих устройств ZONT.
```

Если учётные данные отсутствуют или неверны, сервер немедленно завершается с
пояснением в stderr; MCP-клиенты показывают этот вывод в журналах сервера.

## Известные ограничения

- Телеметрия OpenTherm доступна только при физически подключённом и настроенном
  адаптере цифровой шины; набор параметров зависит от модели котла.
- Управление температурой ГВС в текущем протоколе команд z3k отсутствует —
  соответствующий инструмент честно сообщает об этом вместо отправки фиктивной команды.
- Глубина истории ограничена тарифом ZONT (бесплатный — 3 месяца).
- Создание новых объектов конфигурации (новый контур, режим, датчик) не
  поддерживается — пользуйтесь веб-кабинетом; изменение существующих работает.

Полный обзор границ возможностей: [CAPABILITIES.ru.md](../CAPABILITIES.ru.md).
