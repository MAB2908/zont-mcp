# Contributing / Участие в разработке

**English first, русский вариант ниже.**

## English

Thanks for your interest! This is a small, safety-first project — please read
the boundaries below before proposing changes.

### Setup

```bash
git clone https://github.com/MAB2908/zont-mcp.git
cd zont-mcp
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .
```

### Tests and style

```bash
python -m unittest discover tests    # unit tests (must pass)
pip install ruff && ruff check src tests   # style (line length 100, see pyproject.toml)
```

Both checks run automatically on every push and pull request (GitHub Actions).

### Submitting changes

1. Fork the repository, create a branch.
2. Make the change; keep commits small and described in the imperative
   ("Add …", "Fix …").
3. Add or update a test when the change is testable logic.
4. Open a pull request against `main` and describe what changed and why.

### Project boundaries (important)

- **Never add dangerous z3k commands** (device restart, object deletion,
  SMS/calls from the SIM card, radio-equipment pairing, service tests). The
  exclusion list lives in [CAPABILITIES.md](CAPABILITIES.md).
- **Never log or echo secrets.** Credentials come only from environment
  variables; `get_config` masks device passwords — keep it that way.
- Every configuration-write tool must verify the change by re-reading state —
  the ZONT server answers "ok" to any body.
- Documentation is bilingual: English is primary (`*.md`), Russian versions
  live in `*.ru.md`. Please update both sides together.
- Report security vulnerabilities privately (see [SECURITY.md](SECURITY.md)),
  not in public issues.

---

## Русский

Спасибо за интерес! Проект небольшой и построен вокруг безопасности — прочтите
границы ниже перед предложением изменений.

### Развёртывание

```bash
git clone https://github.com/MAB2908/zont-mcp.git
cd zont-mcp
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .
```

### Тесты и стиль

```bash
python -m unittest discover tests    # модульные тесты (должны проходить)
pip install ruff && ruff check src tests   # стиль (длина строки 100, см. pyproject.toml)
```

Обе проверки запускаются автоматически при каждом изменении (GitHub Actions).

### Отправка изменений

1. Сделайте форк репозитория, создайте ветку.
2. Внесите изменение; коммиты — небольшие, с описанием в повелительном
   наклонении («Добавить…», «Исправить…»).
3. Для проверяемой логики добавьте или обновите тест.
4. Откройте запрос на слияние в `main` и опишите, что изменено и почему.

### Границы проекта (важно)

- **Никогда не добавляйте опасные команды z3k** (перезагрузка прибора,
  удаление объектов, СМС/звонки с SIM-карты, привязка радиооборудования,
  сервисные тесты). Список исключений — в [CAPABILITIES.ru.md](CAPABILITIES.ru.md).
- **Никогда не выводите секреты в журналы и ответы.** Учётные данные — только
  из переменных окружения; `get_config` маскирует пароли устройства —
  сохраняйте это поведение.
- Каждый инструмент записи настроек обязан проверять изменение перечитыванием
  состояния — сервер ZONT отвечает «ok» на любое тело.
- Документация двуязычна: основной язык английский (`*.md`), русские версии —
  в `*.ru.md`. Обновляйте обе стороны вместе.
- Об уязвимостях сообщайте приватно (см. [SECURITY.md](SECURITY.md)),
  а не через публичные задачи.
