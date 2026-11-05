# Security / Безопасность

Credential handling rules and network boundaries of ZontMCP.
Правила обращения с учётными данными и границы сетевого взаимодействия.

**[Двуязычный документ — English first, русский ниже]**

---

## Where secrets live / Где хранятся секреты

All credentials live only in the local `.env` file in the project root
(excluded from the repository via `.gitignore`), or in environment variables:

```
ZONT_CLIENT_EMAIL=...   # ZONT account email / логин аккаунта ZONT
ZONT_TOKEN=...          # permanent API token (preferred) / постоянный токен API
ZONT_LOGIN=             # only for initial token retrieval / только для получения токена
ZONT_PASSWORD=
```

No other files, documentation pages, tool responses, logs or release archives
contain secrets. Device passwords in `get_config` responses are masked as `***`
by default (the `reveal_secrets` parameter exists for local recovery).
Local backups in `zont_config_backups/` DO contain device passwords — they are
for local recovery only, never for sharing or committing.

/ Все учётные данные — только в локальном файле `.env` в корне проекта
(исключён из репозитория через `.gitignore`) или в переменных окружения.
Ни один другой файл, страница документации, ответ инструмента, журнал или
архив релиза не содержит секретов. Пароли устройства в ответах `get_config`
по умолчанию маскируются как `***` (параметр `reveal_secrets` существует для
локального восстановления). Локальные копии в `zont_config_backups/` СОДЕРЖАТ
пароли устройства — только для локального восстановления, никогда для
публикации.

## Reporting a vulnerability / Сообщение об уязвимости

Use GitHub **Private Vulnerability Reporting** (the "Security" tab →
"Report a vulnerability"). Please do not open public issues for security
problems. Expect a response within a few days.

/ Используйте встроенный механизм GitHub **Private Vulnerability Reporting**
(вкладка «Security» → «Report a vulnerability»). Не открывайте публичные задачи
для проблем безопасности. Ответ — в течение нескольких дней.

## Network boundaries / Сетевые границы

The server talks to exactly two endpoints and nothing else:

- `https://my.zont.online/api` — reading, commands, history, archives;
- `https://lk.zont-online.ru/api` — device configuration writes.

No third parties, no telemetry, no update checks. HTTP requests are made by
`httpx` directly, without proxies or external services. The server opens no
listening ports — it communicates with the MCP client over stdio.

/ Сервер обращается ровно к двум адресам и ни к каким иным:
`https://my.zont.online/api` (чтение, команды, история, архивы) и
`https://lk.zont-online.ru/api` (запись настроек устройства). Третьи стороны
не задействуются; запросы выполняет библиотека `httpx` напрямую, без прокси и
сторонних служб. Сервер не открывает входящих портов — обмен с MCP-клиентом
идёт через stdio.

## Code rules / Правила кода

1. The token and email are read once in `ZontClient.from_env()` and go only
   into request headers; logs contain method names and bodies without headers.
2. Tool responses are built from device data; no tool requests device
   passwords, and `get_config` masks them.
3. Dangerous firmware commands (restart, object deletion, SMS/calls, radio
   pairing, service tests) are not exposed — see the command table in
   `CAPABILITIES.md`.
4. `zont_archives/` (downloaded data archives) contains only device telemetry
   and is excluded from the repository.

/ 1. Токен и почта читаются один раз в `ZontClient.from_env()` и передаются
только в заголовки запросов; в журнал попадают только имена методов и тела
без заголовков. 2. Ответы инструментов строятся из данных устройств; ни один
инструмент не запрашивает пароли устройства, `get_config` их маскирует.
3. Опасные команды прошивки (перезагрузка, удаление объектов, СМС/звонки,
привязка радиооборудования, сервисные тесты) не включены — см. таблицу команд
в `CAPABILITIES.md`. 4. `zont_archives/` содержит только телеметрию устройства
и исключён из репозитория.

## Recommendations / Рекомендации пользователю

- Rotate the token via the web cabinet (API access section) on any suspicion
  of leakage.
- Do not store `.env` in cloud storage and do not paste it into AI chats:
  saying "the variable is set" is enough.
- Keep any `.env` backup copies in the same protected directory.

/ Ротация токена — через кабинет (раздел доступа API) при любом подозрении на
утечку. Не размещайте `.env` в облачных хранилищах и не пересылайте в диалогах
с ИИ: достаточно сказать, что значение добавлено. Резервные копии `.env`, если
создаёте, держите в том же защищённом каталоге.
