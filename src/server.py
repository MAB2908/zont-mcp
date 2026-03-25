"""
ZONT MCP Server
MCP-сервер для управления системой отопления ZONT через ИИ.

Транспорт: stdio (стандарт для локальных MCP-серверов).
Авторизация: токен ZONT через переменные окружения.

Переменные окружения:
    ZONT_CLIENT_EMAIL — адрес электронной почты (обязательно)
    ZONT_TOKEN        — токен авторизации (предпочтительно)
    ZONT_LOGIN        — логин (для первичного получения токена)
    ZONT_PASSWORD     — пароль (для первичного получения токена)
"""

import logging
import sys
import os
from pathlib import Path

from dotenv import load_dotenv

# Загрузить .env из корня проекта (на уровень выше src/)
load_dotenv(Path(__file__).parent.parent / ".env")

# Добавить src в путь для импортов
sys.path.insert(0, os.path.dirname(__file__))

from mcp.server.fastmcp import FastMCP
from zont_client import ZontClient, ZontAPIError
from tools import devices, heating, control, history, analytics

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("zont-mcp")


def create_server() -> FastMCP:
    """Создать и настроить MCP-сервер."""
    mcp = FastMCP(
        name="zont-mcp",
        instructions=(
            "MCP-сервер для управления системой отопления ZONT через ИИ. "
            "Поддерживает все устройства ZONT: BAXI Connect+, H-2000+, SMART NEW, Climatic и др. "
            "Инструменты: чтение состояния, управление отоплением, история, охрана, диагностика."
        ),
    )

    # Инициализация клиента
    try:
        client = ZontClient.from_env()
    except ZontAPIError as e:
        logger.error("Ошибка инициализации клиента ZONT: %s", e)
        sys.exit(1)

    # Получить токен если не задан
    if not client.token:
        if client.login and client.password:
            logger.info("Токен не задан, получаю через get_authtoken...")
            try:
                token = client.get_authtoken()
                logger.info("Токен получен успешно.")
                # Вывести токен для сохранения пользователем
                print(
                    f"[ZONT MCP] Получен токен: {token}\n"
                    f"Сохраните его в ZONT_TOKEN чтобы не запрашивать каждый раз.",
                    file=sys.stderr,
                )
            except ZontAPIError as e:
                logger.error("Не удалось получить токен: %s", e)
                sys.exit(1)
        else:
            logger.error(
                "Не задан ни ZONT_TOKEN, ни пара ZONT_LOGIN + ZONT_PASSWORD."
            )
            sys.exit(1)

    # Регистрация инструментов по группам
    devices.register(mcp, client)
    heating.register(mcp, client)
    control.register(mcp, client)
    history.register(mcp, client)
    analytics.register(mcp, client)

    logger.info(
        "ZONT MCP сервер запущен. Клиент: %s.",
        client.client_email,
    )

    return mcp


def main():
    mcp = create_server()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
