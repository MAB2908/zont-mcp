"""
Инструменты группы «Управление входами/выходами и охраной».
Группа 3: реле, пользовательские команды, охранные зоны.
"""

import json

from mcp.server.fastmcp import FastMCP

from zont_client import ZontAPIError, ZontClient


def register(mcp: FastMCP, client: ZontClient) -> None:

    @mcp.tool()
    def set_relay(
        device_id: int,
        portname: str,
        enabled: bool,
    ) -> str:
        """
        Включить или выключить реле (дискретный выход) устройства.

        Параметры:
            device_id: идентификатор устройства.
            portname:  имя порта реле (из z3k_config или io устройства).
                       Примеры: "relay1", "relay2", "siren".
            enabled:   True — включить, False — выключить.

        Используй для управления насосами, клапанами, сиренами и любым
        оборудованием, подключённым к дискретным выходам контроллера.
        """
        try:
            result = client.set_io_port(
                device_id=device_id,
                portname=portname,
                port_type="bool",
                value=enabled,
            )
            return json.dumps({
                "ok": result.get("ok"),
                "device_id": device_id,
                "portname": portname,
                "state": "включено" if enabled else "выключено",
            }, ensure_ascii=False)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def set_io_port_value(
        device_id: int,
        portname: str,
        port_type: str,
        value: str,
    ) -> str:
        """
        Установить произвольное значение входа/выхода устройства.

        Параметры:
            device_id:  идентификатор устройства.
            portname:   имя порта из конфигурации устройства.
            port_type:  тип порта: "bool", "temperature", "auto-ignition" и др.
            value:      значение в виде строки (будет преобразовано в нужный тип).
                        Для bool: "true"/"false".
                        Для temperature: "22.5".
                        Для auto-ignition: '{"state": "enabled"}' или '{"state": "disabled"}'.

        Используй set_relay для простых булевых портов. Этот инструмент — для
        портов с нестандартными типами значений.
        """
        import ast
        try:
            # Попытка разобрать значение
            try:
                parsed_value = ast.literal_eval(value)
            except (ValueError, SyntaxError, TypeError):
                parsed_value = value

            result = client.set_io_port(
                device_id=device_id,
                portname=portname,
                port_type=port_type,
                value=parsed_value,
            )
            return json.dumps({
                "ok": result.get("ok"),
                "device_id": device_id,
                "portname": portname,
                "port_type": port_type,
                "value_set": parsed_value,
            }, ensure_ascii=False)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def send_custom_command(device_id: int, command_id: int) -> str:
        """
        Отправить пользовательскую команду устройству.

        Параметры:
            device_id:  идентификатор устройства.
            command_id: идентификатор команды из настроек (z3k_config.custom_controls[].commands[].id).

        Пользовательские команды настраиваются в веб-интерфейсе ZONT
        в разделе «Элементы управления». Они могут активировать любое
        доступное действие: включить режим отопления, управлять реле и т.д.

        Внимание: команда отправляется только если устройство на связи.
        Метод возвращает ok независимо от результата доставки.
        """
        try:
            result = client.send_command(device_id=device_id, command_id=command_id)
            return json.dumps({
                "ok": result.get("ok"),
                "device_id": device_id,
                "command_id": command_id,
                "message": "Команда отправлена (доставка не гарантирована).",
            }, ensure_ascii=False)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def get_custom_controls(device_id: int) -> str:
        """
        Получить список пользовательских команд и элементов управления.

        Параметры:
            device_id: идентификатор устройства.

        Возвращает записи двух видов (реальные разделы конфигурации):
        - kind=command — команды из раздела commands (например «Включить реле»);
          их id передавайте в send_custom_command;
        - kind=web_element — веб-элементы из раздела web_elements (кнопки,
          переключатели); их id передавайте в change_web_element.
        """
        try:
            data = client.get_devices(load_io=False)
            devices = data.get("devices", [])
            device = next((d for d in devices if d.get("id") == device_id), None)
            if not device:
                return f"Устройство {device_id} не найдено."

            cfg = device.get("z3k_config", {})
            result = []
            for cmd in cfg.get("commands", []) or []:
                result.append({
                    "kind": "command",
                    "id": cmd.get("id"),
                    "name": cmd.get("name"),
                    "objectid": cmd.get("objectid"),
                })
            for el in cfg.get("web_elements", []) or []:
                result.append({
                    "kind": "web_element",
                    "id": el.get("id"),
                    "name": el.get("name"),
                    "type": el.get("type"),
                })
            return json.dumps(result, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def get_guard_zones(device_id: int) -> str:
        """
        Получить список охранных зон устройства с текущим состоянием (охрана вкл/выкл).

        Параметры:
            device_id: идентификатор устройства.
        """
        try:
            data = client.get_devices(load_io=True)
            devices = data.get("devices", [])
            device = next((d for d in devices if d.get("id") == device_id), None)
            if not device:
                return f"Устройство {device_id} не найдено."

            z3k_config = device.get("z3k_config", {})
            io = device.get("io", {})
            z3k_state = io.get("z3k-state", {})
            zones = z3k_config.get("guard_zones", [])

            result = []
            for z in zones:
                zid = str(z.get("id"))
                zs = z3k_state.get(zid, {})
                result.append({
                    "id": z.get("id"),
                    "name": z.get("name"),
                    "is_guarded": zs.get("is_guarded"),
                    "is_alarmed": zs.get("is_alarmed"),
                })
            return json.dumps(result, ensure_ascii=False, indent=2)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def set_guard_zone(device_id: int, zone_id: int, enable: bool) -> str:
        """
        Поставить охранную зону на охрану или снять с охраны.

        Параметры:
            device_id: идентификатор устройства.
            zone_id:   идентификатор охранной зоны (из get_guard_zones).
            enable:    True — поставить на охрану, False — снять с охраны.
        """
        try:
            result = client.set_guard(
                device_id=device_id,
                zone_id=zone_id,
                enable=enable,
            )
            return json.dumps({
                "ok": result.get("ok"),
                "device_id": device_id,
                "zone_id": zone_id,
                "state": "на охране" if enable else "снята с охраны",
            }, ensure_ascii=False)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"
