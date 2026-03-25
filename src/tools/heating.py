"""
Инструменты группы «Управление отоплением».
Группа 2: переключение режимов, целевые температуры, ГВС, настройки режимов.
"""

import json
from mcp.server.fastmcp import FastMCP
from zont_client import ZontClient, ZontAPIError


def register(mcp: FastMCP, client: ZontClient) -> None:

    @mcp.tool()
    def set_heating_mode(device_id: int, circuit_id: int, mode_id: int) -> str:
        """
        Переключить режим отопления в конкретном контуре.

        Параметры:
            device_id:  идентификатор устройства.
            circuit_id: идентификатор контура (из get_heating_circuits).
            mode_id:    идентификатор режима (из available_modes в get_heating_circuits).

        Включение и выключение контура выполняется только через смену режима.
        Режим «Антизаморозка» или «Выключен» эффективно выключает нагрев.

        Доставка команды гарантирована: сервер повторяет до подтверждения устройством.
        """
        try:
            result = client.send_z3k_command(
                device_id=device_id,
                command={
                    "type": "update_heating_mode",
                    "object_id": circuit_id,
                    "mode": mode_id,
                },
                is_guaranteed=True,
            )
            return json.dumps({
                "ok": result.get("ok"),
                "device_id": device_id,
                "circuit_id": circuit_id,
                "mode_id": mode_id,
                "message": "Режим отопления отправлен. Доставка гарантирована.",
            }, ensure_ascii=False)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def set_heating_mode_all(device_id: int, mode_id: int) -> str:
        """
        Переключить режим отопления сразу во всех контурах устройства.

        Параметры:
            device_id: идентификатор устройства.
            mode_id:   идентификатор режима.

        Используй, когда нужно одной командой изменить состояние всей системы
        (например, «Эконом» на время отъезда или «Комфорт» при возвращении).
        """
        try:
            result = client.send_z3k_command(
                device_id=device_id,
                command={
                    "type": "update_heating_mode_all",
                    "mode": mode_id,
                },
                is_guaranteed=True,
            )
            return json.dumps({
                "ok": result.get("ok"),
                "device_id": device_id,
                "mode_id": mode_id,
                "message": "Режим отправлен для всех контуров.",
            }, ensure_ascii=False)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def set_target_temperature(
        device_id: int,
        circuit_id: int,
        target_temp: float,
    ) -> str:
        """
        Задать целевую температуру в конкретном контуре отопления.

        Параметры:
            device_id:   идентификатор устройства.
            circuit_id:  идентификатор контура.
            target_temp: целевая температура в градусах Цельсия.

        Внимание: целевая температура имеет приоритет над текущим режимом.
        Это «ручная коррекция» — действует до следующей смены режима.
        Допустимый диапазон указан в полях temp_min / temp_max контура.
        """
        try:
            result = client.send_z3k_command(
                device_id=device_id,
                command={
                    "type": "update_target_temp",
                    "object_id": circuit_id,
                    "target_temp": target_temp,
                },
                is_guaranteed=True,
            )
            return json.dumps({
                "ok": result.get("ok"),
                "device_id": device_id,
                "circuit_id": circuit_id,
                "target_temp": target_temp,
                "message": "Целевая температура отправлена.",
            }, ensure_ascii=False)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def set_dhw_temperature(
        device_id: int,
        circuit_id: int,
        target_temp: float,
    ) -> str:
        """
        Задать целевую температуру горячего водоснабжения (ГВС).

        Параметры:
            device_id:   идентификатор устройства.
            circuit_id:  идентификатор контура ГВС.
            target_temp: целевая температура в градусах Цельсия (обычно 45–65°C).

        Применимо только если контур настроен как ГВС и котёл управляется
        по цифровой шине (OpenTherm, E-Bus и аналогичные).
        """
        try:
            result = client.send_z3k_command(
                device_id=device_id,
                command={
                    "type": "update_dhw_target_temp",
                    "object_id": circuit_id,
                    "target_temp": target_temp,
                },
                is_guaranteed=True,
            )
            return json.dumps({
                "ok": result.get("ok"),
                "device_id": device_id,
                "circuit_id": circuit_id,
                "dhw_target_temp": target_temp,
                "message": "Температура ГВС отправлена.",
            }, ensure_ascii=False)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def update_mode_temperatures(
        device_id: int,
        circuit_id: int,
        mode_id: int,
        target_temp: float,
    ) -> str:
        """
        Изменить целевую температуру конкретного режима отопления в настройках контура.

        Параметры:
            device_id:   идентификатор устройства.
            circuit_id:  идентификатор контура.
            mode_id:     идентификатор режима (из available_modes).
            target_temp: новая целевая температура режима в градусах Цельсия.

        Это постоянное изменение настройки режима — в отличие от set_target_temperature,
        которая задаёт временную коррекцию. После изменения режим будет всегда
        поддерживать новую температуру.
        """
        try:
            result = client.send_z3k_command(
                device_id=device_id,
                command={
                    "type": "update_mode_target_temp",
                    "object_id": circuit_id,
                    "mode_id": mode_id,
                    "target_temp": target_temp,
                },
                is_guaranteed=True,
            )
            return json.dumps({
                "ok": result.get("ok"),
                "device_id": device_id,
                "circuit_id": circuit_id,
                "mode_id": mode_id,
                "new_target_temp": target_temp,
                "message": "Температура режима изменена.",
            }, ensure_ascii=False)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def update_device_settings(device_id: int, settings: dict) -> str:
        """
        Обновить настройки устройства напрямую через метод update_device_settings.

        Параметры:
            device_id: идентификатор устройства.
            settings:  словарь настроек. Пример для старых термостатов:
                       {"thermostat": {"comfort_temp": 22, "economy_temp": 18}}

        Используй для устройств, не поддерживающих команды z3k (старые модели H-1, H-2).
        Для новых контроллеров (H-2000+, SMART NEW, BAXI Connect+) предпочтительны
        команды send_z3k_command через set_heating_mode и set_target_temperature.
        """
        try:
            result = client.update_device_settings(device_id=device_id, settings=settings)
            return json.dumps({
                "ok": result.get("ok"),
                "device_id": device_id,
                "updated": result,
            }, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"
