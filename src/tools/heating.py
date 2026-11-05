"""
Инструменты группы «Управление отоплением».
Группа 2: переключение режимов, целевые температуры, ГВС, настройки режимов.

Команды соответствуют реальному протоколу send_z3k_command (проверено
2026-10-25 на живом устройстве BAXI Connect+ и по коду официального
веб-приложения lk.zont-online.ru).
"""

import json

from mcp.server.fastmcp import FastMCP

from zont_client import ZontAPIError, ZontClient


def register(mcp: FastMCP, client: ZontClient) -> None:

    @mcp.tool()
    def set_heating_mode(device_id: int, circuit_id: int, mode_id: int) -> str:
        """
        Переключить режим отопления в конкретном контуре.

        Параметры:
            device_id:  идентификатор устройства.
            circuit_id: идентификатор контура (из get_heating_circuits).
            mode_id:    идентификатор режима (id из heating_modes конфигурации,
                        например «Комфорт», «Эконом», «Выключен»).

        Включение и выключение контура выполняется только через смену режима.
        Режим «Антизаморозка» или «Выключен» эффективно выключает нагрев.

        Доставка команды гарантирована: сервер повторяет до подтверждения устройством.
        """
        try:
            result = client.send_z3k_command(
                device_id=device_id,
                command_name="SelectHeatingModeForCircuit",
                object_id=circuit_id,
                command_args={"mode_id": mode_id},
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
            mode_id:   идентификатор режима (id из heating_modes конфигурации).

        Используй, когда нужно одной командой изменить состояние всей системы
        (например, «Эконом» на время отъезда или «Комфорт» при возвращении).
        """
        try:
            result = client.send_z3k_command(
                device_id=device_id,
                command_name="SelectHeatingMode",
                object_id=mode_id,
                command_args={"state": 1},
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
            target_temp: целевая температура в градусах Цельсия (как на слайдере
                         веб-кабинета, шаг 0,5).

        Внимание: целевая температура имеет приоритет над текущим режимом.
        Это «ручная коррекция» — действует до следующей смены режима.
        Шаг задания — поле temp_step конфигурации (обычно 0,5 °C); диапазон
        подачи теплоносителя — поля water_min_temperature / water_max_temperature
        контура (см. get_heating_circuits).
        """
        try:
            result = client.send_z3k_command(
                device_id=device_id,
                command_name="TargetTemperature",
                object_id=circuit_id,
                command_args={"value": target_temp},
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

        ВНИМАНИЕ (октябрь 2026): команда управления ГВС отсутствует в текущем
        протоколе send_z3k_command — официальное веб-приложение ZONT такой
        команды не отправляет. Инструмент честно сообщает об отсутствии
        поддержки. Температуру ГВС можно изменить в веб-кабинете
        lk.zont-online.ru или на панели котла.
        """
        return json.dumps({
            "ok": False,
            "device_id": device_id,
            "circuit_id": circuit_id,
            "supported": False,
            "message": (
                "Команда управления ГВС отсутствует в текущем протоколе z3k "
                "(send_z3k_command). Измените температуру ГВС в веб-кабинете "
                "lk.zont-online.ru или на панели котла."
            ),
        }, ensure_ascii=False)

    @mcp.tool()
    def update_mode_temperatures(
        device_id: int,
        circuit_id: int,
        mode_id: int,
        target_temp: float,
    ) -> str:
        """
        Изменить целевую температуру конкретного режима отопления в настройках контура.

        ВНИМАНИЕ (октябрь 2026): постоянное изменение температуры режима — это
        правка конфигурации устройства (heating_modes), а не команда; в текущем
        протоколе send_z3k_command такая команда отсутствует — официальное
        веб-приложение ZONT меняет температуры режимов через сохранение
        конфигурации. Инструмент честно сообщает об отсутствии поддержки.
        Измените температуру режима в веб-кабинете lk.zont-online.ru.
        """
        return json.dumps({
            "ok": False,
            "device_id": device_id,
            "circuit_id": circuit_id,
            "mode_id": mode_id,
            "supported": False,
            "message": (
                "Постоянное изменение температуры режима недоступно через "
                "протокол z3k (это правка конфигурации, а не команда). "
                "Измените температуру режима в веб-кабинете lk.zont-online.ru."
            ),
        }, ensure_ascii=False)

    @mcp.tool()
    def update_device_settings(device_id: int, device_settings: dict) -> str:
        """
        Изменить СКАЛЯРНЫЕ поля устройства (метод API update_device).

        Параметры:
            device_id: идентификатор устройства.
            device_settings: плоский словарь скалярных полей, например:
                       {"name": "Новое имя", "individual_device_note": "заметка"}

        ВАЖНО (обратный анализ веб-приложения, 2026-10-25): update_device
        применяет ТОЛЬКО скалярные поля верхнего уровня. Секции z3k_config
        (контуры, режимы, датчики, кривые) этим методом НЕ записываются —
        сервер отвечает ok, но молча игнорирует их. Для секций используйте
        специализированные инструменты группы «Настройки»
        (update_heating_circuit_settings и другие) — они пишут через
        save_z3k_config и проверяют применение перечитыванием.
        """
        try:
            result = client.update_device_settings(
                device_id=device_id, device_settings=device_settings
            )
            return json.dumps({
                "ok": result.get("ok"),
                "device_id": device_id,
                "updated": result,
            }, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"
