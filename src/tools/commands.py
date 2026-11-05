"""
Инструменты группы «Команды и архивы».
Дополнительные безопасные команды z3k (временные режимы, сценарии,
элементы управления) и работа с архивами данных устройства.

Форматы команд извлечены из кода официального веб-приложения
lk.zont-online.ru и проверены на живом устройстве 2026-10-25.
"""

import json
import re
import time
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from zont_client import ZontAPIError, ZontClient

ARCHIVE_DIR = Path("zont_archives")


def register(mcp: FastMCP, client: ZontClient) -> None:

    @mcp.tool()
    def set_temporary_heating_mode(
        device_id: int,
        mode_id: int,
        duration_minutes: int,
        hour: int | None = None,
        minute: int | None = None,
    ) -> str:
        """
        Включить режим отопления на ограниченное время (временный режим).

        Параметры:
            device_id:        идентификатор устройства.
            mode_id:          идентификатор режима (из heating_modes, например «Эконом»).
            duration_minutes: длительность действия в минутах.
            hour, minute:     необязательное время суток (местное), до которого
                              действует режим; при указании оба поля обязательны.

        По истечении срока или после reset_temporary_heating_mode система
        вернётся к прежнему режиму автоматически.
        """
        try:
            args: dict = {"duration": duration_minutes}
            if hour is not None and minute is not None:
                args["hour"] = hour
                args["minute"] = minute
            result = client.send_z3k_command(
                device_id=device_id,
                command_name="SelectHeatingModeTemporary",
                object_id=mode_id,
                command_args=args,
                is_guaranteed=True,
            )
            return json.dumps({
                "ok": result.get("ok"),
                "device_id": device_id, "mode_id": mode_id,
                "duration_minutes": duration_minutes,
                "message": "Временный режим отправлен; по истечении срока вернётся прежний.",
            }, ensure_ascii=False)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def reset_temporary_heating_mode(device_id: int, mode_id: int) -> str:
        """
        Отменить временный режим и вернуть прежний режим отопления.

        Параметры:
            device_id: идентификатор устройства.
            mode_id:   идентификатор временного режима, который отменяем.
        """
        try:
            result = client.send_z3k_command(
                device_id=device_id,
                command_name="ResetHeatingModeTemporary",
                object_id=mode_id,
                command_args=None,
                is_guaranteed=True,
            )
            return json.dumps({
                "ok": result.get("ok"),
                "device_id": device_id, "mode_id": mode_id,
                "message": "Отмена временного режима отправлена.",
            }, ensure_ascii=False)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def run_scenario(device_id: int, scenario_id: int) -> str:
        """
        Запустить сценарий (цепочку действий, настроенную в веб-кабинете).

        Параметры:
            device_id:   идентификатор устройства.
            scenario_id: идентификатор сценария (из get_config → custom_controls
                         или раздела «Сценарии» кабинета).

        Сценарий выполняет ровно те действия, которые настроены в кабинете.
        """
        try:
            result = client.send_z3k_command(
                device_id=device_id,
                command_name="RunScenario",
                object_id=scenario_id,
                command_args=None,
                is_guaranteed=True,
            )
            return json.dumps({
                "ok": result.get("ok"),
                "device_id": device_id, "scenario_id": scenario_id,
                "message": "Сценарий запущен.",
            }, ensure_ascii=False)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def change_web_element(
        device_id: int, element_id: int, state: int, value: float | None = None,
    ) -> str:
        """
        Переключить пользовательский элемент управления (кнопку/переключатель).

        Параметры:
            device_id:  идентификатор устройства.
            element_id: идентификатор элемента (из get_custom_controls).
            state:      целочисленное состояние (0 — выключено, 1 — включено;
                        значение 2 используется приложением при передаче value).
            value:      необязательное числовое значение элемента.

        Элементы и их коды состояний настраиваются в веб-кабинете;
        перед вызовом сверьтесь с get_custom_controls.
        """
        try:
            args: dict = {"state": state}
            if value is not None:
                args["value"] = value
            result = client.send_z3k_command(
                device_id=device_id,
                command_name="ChangeWebElementState",
                object_id=element_id,
                command_args=args,
                is_guaranteed=False,
            )
            return json.dumps({
                "ok": result.get("ok"),
                "device_id": device_id, "element_id": element_id,
                "state": state, "value": value,
                "message": "Команда элементу отправлена (однократная доставка).",
            }, ensure_ascii=False)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def generate_data_archive(
        device_id: int, hours: int,
    ) -> str:
        """
        Создать архив данных устройства за период (для скачивания).

        Параметры:
            device_id: идентификатор устройства.
            hours:     глубина архива в часах от текущего момента.

        Возвращает идентификатор архива для download_data_archive.
        """
        try:
            now = int(time.time())
            result = client.generate_archive(
                device_id=device_id,
                mintime=now - hours * 3600,
                maxtime=now,
                split_by="days",
            )
            return json.dumps({
                "ok": result.get("ok"),
                "device_id": device_id,
                "archive": result,
                "message": "Архив запрошен; идентификатор — в ответе.",
            }, ensure_ascii=False, default=str)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def download_data_archive(archive_id: str) -> str:
        """
        Скачать созданный архив данных и сохранить в файл.

        Параметры:
            archive_id: идентификатор из ответа generate_data_archive.

        Файл сохраняется в каталог zont_archives рядом с сервером
        (создаётся автоматически), имя — по идентификатору архива.
        В ответе — путь к файлу и его размер.
        """
        try:
            content = client.download_generated_archive(archive_id)
            safe = re.sub(r"[^A-Za-z0-9_.-]", "_", archive_id) or "archive"
            ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
            path = ARCHIVE_DIR / f"{safe}.zip"
            path.write_bytes(content)
            return json.dumps({
                "ok": True,
                "file": str(path.resolve()),
                "size_bytes": len(content),
            }, ensure_ascii=False)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"
