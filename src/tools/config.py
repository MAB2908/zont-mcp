"""
Инструменты группы «Настройки конфигурации».
Запись настроек через конверт device_settings (метод update_device) —
тот же механизм, которым пользуется веб-кабинет lk.zont-online.ru.

Формат проверен 2026-10-25. Ключевое свойство сервера: он отвечает
{"ok": true} на любые тела, включая нераспознанные, поэтому каждый
инструмент записи проверяет результат перечитыванием конфигурации
и сообщает фактическое состояние после записи.

Перед каждой записью автоматически сохраняется локальная резервная копия
прежней конфигурации (каталог zont_config_backups). Чтение get_config
по умолчанию скрывает секретные поля (пароли) — см. reveal_secrets.
"""

import json
import time
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from zont_client import ZontAPIError, ZontClient

# Секретные поля: скрываются в get_config по умолчанию.
SECRET_FIELDS = {"password", "pass", "usbpassword"}

# Каталог локальных резервных копий конфигурации (снимок ДО каждой записи).
# config.py лежит в <корень>/src/tools/ — корень на три уровня выше.
BACKUP_DIR = Path(__file__).resolve().parent.parent.parent / "zont_config_backups"

# Секции конфигурации z3k, доступные для записи (карты «id → поля»).
MAP_SECTIONS = {
    "heating_circuits": "контуры отопления",
    "heating_modes": "режимы отопления",
    "wired_temperature_sensors": "проводные датчики температуры",
    "analog_temperature_sensors": "аналоговые датчики температуры",
    "radiosensors": "радиодатчики",
    "analog_inputs": "аналоговые входы",
    "boiler_adapters": "адаптеры котла",
    "relay_controls": "реле",
    "guard_zones": "охранные зоны",
    "calibration_tables": "калибровочные таблицы (погодные кривые)",
    "custom_controls": "пользовательские элементы управления",
    "time_intervals": "интервалы расписания",
    "interval_timetables": "расписания",
    "web_elements": "веб-элементы",
}


def _get_device(client: ZontClient, device_id: int) -> dict:
    devices = client.get_devices(load_io=False).get("devices", [])
    for d in devices:
        if d.get("id") == device_id:
            return d
    raise ZontAPIError(f"Устройство {device_id} не найдено в аккаунте")


def _find_object(section_data, object_id):
    return next(
        (o for o in (section_data or []) if str(o.get("id")) == str(object_id)),
        None,
    )


def _redact(node):
    """Заменить значения секретных полей на '***' (рекурсивно, на копии)."""
    if isinstance(node, dict):
        return {
            k: ("***" if k in SECRET_FIELDS and v else _redact(v))
            for k, v in node.items()
        }
    if isinstance(node, list):
        return [_redact(v) for v in node]
    return node


def _backup_config(device_id: int, cfg: dict) -> Path:
    """Сохранить снимок конфигурации ПЕРЕД изменением (принятый порядок .bak).

    Файл содержит секреты устройства и предназначен только для локального
    хранения и восстановления — не переносить в документацию и архивы.
    """
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = BACKUP_DIR / f"device_{device_id}_{stamp}.json"
    counter = 0
    while path.exists():  # несколько записей в одну секунду
        counter += 1
        path = BACKUP_DIR / f"device_{device_id}_{stamp}_{counter}.json"
    path.write_text(
        json.dumps(cfg, ensure_ascii=False, indent=1, default=str),
        encoding="utf-8",
    )
    return path


def _save_and_verify(
    client: ZontClient,
    device_id: int,
    section: str,
    object_id: int,
    fields: dict,
    retries: int = 5,
) -> tuple[bool, dict, dict, Path]:
    """Изменить поля объекта секции z3k_config методом save_z3k_config.

    Цикл как в официальном веб-приложении (перехвачен 2026-10-25):
    прочитать весь конфиг → изменить поля в своей копии → отправить конфиг
    ЦЕЛИКОМ → перечитать и сверить. Прежний путь через update_device секции
    не применял вовсе (сервер отвечал ok и молча игнорировал).

    Перед изменением сохраняет резервную копию прежнего конфига
    в каталог zont_config_backups.

    Возвращает (применено ли, значения полей до, значения полей после,
    путь к резервной копии).
    """
    d = _get_device(client, device_id)
    cfg = d.get("z3k_config", {})
    obj = _find_object(cfg.get(section), object_id)
    if obj is None:
        ids = [str(o.get("id")) for o in (cfg.get(section) or [])]
        raise ZontAPIError(
            f"Объект {object_id} не найден в разделе «{section}». "
            f"Идентификаторы раздела: {', '.join(ids) or '—'}")
    backup_path = _backup_config(device_id, cfg)
    before = {k: obj.get(k) for k in fields}
    obj.update(fields)
    client.save_z3k_config(device_id, cfg)
    time.sleep(3)
    applied, after = False, {}
    for attempt in range(retries):
        d2 = _get_device(client, device_id)
        obj2 = _find_object(d2.get("z3k_config", {}).get(section), object_id) or {}
        after = {k: obj2.get(k) for k in fields}
        if all(after.get(k) == fields[k] for k in fields):
            applied = True
            break
        time.sleep(4)
    return applied, before, after, backup_path


def register(mcp: FastMCP, client: ZontClient) -> None:

    @mcp.tool()
    def get_config(
        device_id: int,
        section: str | None = None,
        reveal_secrets: bool = False,
    ) -> str:
        """
        Прочитать конфигурацию устройства (z3k_config) целиком или один раздел.

        Параметры:
            device_id: идентификатор устройства.
            section:   необязательное имя раздела, например heating_circuits,
                       heating_modes, calibration_tables, radiosensors.
                       Без него возвращается вся конфигурация (может быть велика).
            reveal_secrets: по умолчанию False — секретные поля (password,
                       usbpassword, пароль Wi-Fi) заменяются на '***'.
                       True — показать как есть (только для локального
                       восстановления и диагностики; не копируйте в документы).

        Используй перед изменением настроек, чтобы узнать идентификаторы объектов
        и текущие значения полей.
        """
        try:
            d = _get_device(client, device_id)
            cfg = d.get("z3k_config", {})
            if not reveal_secrets:
                cfg = _redact(cfg)
            if section:
                part = cfg.get(section)
                if part is None:
                    return f"Раздел «{section}» не найден. Доступные: " + \
                        ", ".join(cfg.keys())
                return json.dumps(part, ensure_ascii=False, indent=1, default=str)
            brief = {k: v for k, v in cfg.items() if k != "unknown"}
            return json.dumps(brief, ensure_ascii=False, indent=1, default=str)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def update_heating_circuit_settings(
        device_id: int, circuit_id: int, settings: dict,
    ) -> str:
        """
        Изменить настройки контура отопления (постоянная правка конфигурации).

        Параметры:
            device_id:  идентификатор устройства.
            circuit_id: идентификатор контура (из get_config/heating_circuits).
            settings:   поля для изменения, например:
                        {"water_min_temperature": 40, "water_max_temperature": 80,
                         "hysteresis": 2, "turn_off_delay": 300}

        Допустимые поля и границы смотрите в get_config → heating_circuits.
        Ограничение прошивки: для контуров типа «Контур котла» поле
        water_min_temperature допускает значения 0–40.

        Инструмент проверяет применение перечитыванием конфигурации
        (запись выполняется методом save_z3k_config — целиком весь конфиг,
        как это делает официальное веб-приложение).
        """
        try:
            applied, before, after, backup_path = _save_and_verify(
                client, device_id, "heating_circuits", circuit_id, settings)
            return json.dumps({
                "ok": applied,
                "device_id": device_id, "circuit_id": circuit_id,
                "requested": settings,
                "before": before,
                "after": after,
                "backup_file": str(backup_path),
                "message": "Применено." if applied else
                    "Сервер принял запрос, но изменение не подтвердилось перечитыванием. "
                    "Проверьте имена полей и допустимые границы значений.",
            }, ensure_ascii=False, default=str)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def update_heating_mode_settings(
        device_id: int, mode_id: int, settings: dict,
    ) -> str:
        """
        Изменить настройки режима отопления (постоянная правка конфигурации).

        Параметры:
            device_id: идентификатор устройства.
            mode_id:   идентификатор режима (из get_config → heating_modes).
            settings:  поля для изменения, например:
                       {"hysteresis": 1, "max_modulation_level": 40}

        Температуры зон режима задаются ссылками (setting_register); для смены
        целевой температуры режима удобнее кабинет — здесь меняются числовые
        параметры самого режима.
        """
        try:
            applied, before, after, backup_path = _save_and_verify(
                client, device_id, "heating_modes", mode_id, settings)
            return json.dumps({
                "ok": applied,
                "device_id": device_id, "mode_id": mode_id,
                "requested": settings,
                "before": before,
                "after": after,
                "backup_file": str(backup_path),
                "message": "Применено." if applied else
                    "Изменение не подтвердилось перечитыванием.",
            }, ensure_ascii=False, default=str)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def update_sensor_settings(
        device_id: int, sensor_type: str, sensor_id: int, settings: dict,
    ) -> str:
        """
        Изменить настройки датчика (пороги, уведомления, калибровка).

        Параметры:
            device_id:  идентификатор устройства.
            sensor_type: раздел конфигурации: wired_temperature_sensors,
                        analog_temperature_sensors, radiosensors или analog_inputs.
            sensor_id:  идентификатор датчика в этом разделе.
            settings:  поля для изменения, например:
                       {"upper_threshold": 30, "lower_threshold": 10,
                        "calibration_shift": -0.5}

        Инструмент проверяет применение перечитыванием конфигурации
        (запись выполняется методом save_z3k_config — целиком весь конфиг,
        как это делает официальное веб-приложение).
        """
        try:
            if sensor_type not in MAP_SECTIONS:
                return ("Неизвестный раздел. Допустимо: " +
                        ", ".join(sorted(MAP_SECTIONS)))
            applied, before, after, backup_path = _save_and_verify(
                client, device_id, sensor_type, sensor_id, settings)
            return json.dumps({
                "ok": applied,
                "device_id": device_id, "sensor_type": sensor_type,
                "sensor_id": sensor_id,
                "requested": settings,
                "before": before,
                "after": after,
                "backup_file": str(backup_path),
                "message": "Применено." if applied else
                    "Изменение не подтвердилось перечитыванием.",
            }, ensure_ascii=False, default=str)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def update_weather_curve(
        device_id: int,
        circuit_id: int,
        points: list[list[float]],
        curve_id: int | None = None,
        name: str | None = None,
    ) -> str:
        """
        Задать погодозависимую кривую (ПЗА) контура отопления.

        Параметры:
            device_id:  идентификатор устройства.
            circuit_id: идентификатор контура (из get_config → heating_circuits),
                        кривая привязывается к нему полем pza.
            points:     список пар [уличная_температура, температура_подачи]
                        в °C, например: [[20, 30], [0, 55], [-40, 70]].
            curve_id:   идентификатор существующей кривой из get_config → pzas.
                        Если не указан — берётся кривая, уже привязанная
                        к контуру.
            name:       необязательное новое название кривой.

        Хранилище и кодирование (раскрыто анализом веб-приложения 2026-10-25):
        кривые лежат в разделе pzas, обе оси кодируются формулой
        g2dk(t) = round(10×t + 2730); пример: +20 °C → 2930, −40 °C → 2330.
        Инструмент сам приводит °C к кодированному виду и обратно.

        Создание новой кривой не поддерживается (идентификаторы назначает
        сервер); можно менять существующую — включите ПЗА в веб-кабинете,
        после чего кривая появится в конфигурации.
        """
        try:
            if not points or not all(
                isinstance(p, (list, tuple)) and len(p) == 2 for p in points
            ):
                return "points должен быть списком пар [улица, подача], например [[20, 30], [0, 55]]."
            d = _get_device(client, device_id)
            cfg = d.get("z3k_config", {})
            pzas = cfg.get("pzas") or []
            circuit = _find_object(cfg.get("heating_circuits"), circuit_id)
            if circuit is None:
                return f"Контур {circuit_id} не найден в heating_circuits."
            cid = curve_id if curve_id is not None else circuit.get("pza")
            curve = _find_object(pzas, cid) if cid is not None else None
            if curve is None:
                return ("Кривая не найдена: включите ПЗА для контура в "
                        "веб-кабинете или укажите существующий curve_id из "
                        "get_config → pzas.")
            pts = sorted(points, key=lambda p: p[0], reverse=True)
            # round() без второго аргумента уже возвращает int — кодировка g2dk
            new_x = [round(10 * float(p[0]) + 2730) for p in pts]
            new_y = [round(10 * float(p[1]) + 2730) for p in pts]
            before = {"x": curve.get("x"), "y": curve.get("y"),
                      "name": curve.get("name"), "pza": circuit.get("pza")}
            backup_path = _backup_config(device_id, cfg)
            curve["x"], curve["y"] = new_x, new_y
            if name:
                curve["name"] = name
            circuit["pza"] = curve.get("id")
            client.save_z3k_config(device_id, cfg)
            time.sleep(3)
            applied, after = False, {}
            for attempt in range(5):
                d2 = _get_device(client, device_id)
                cfg2 = d2.get("z3k_config", {})
                curve2 = _find_object(cfg2.get("pzas"), curve.get("id")) or {}
                circuit2 = _find_object(cfg2.get("heating_circuits"), circuit_id) or {}
                after = {"x": curve2.get("x"), "y": curve2.get("y"),
                         "name": curve2.get("name"), "pza": circuit2.get("pza")}
                if (curve2.get("x") == new_x and curve2.get("y") == new_y
                        and circuit2.get("pza") == curve.get("id")):
                    applied = True
                    break
                time.sleep(4)
            decode = lambda axis: [round((v - 2730) / 10, 1) for v in (axis or [])]
            return json.dumps({
                "ok": applied,
                "device_id": device_id, "circuit_id": circuit_id,
                "curve_id": curve.get("id"),
                "points_written": pts,
                "backup_file": str(backup_path),
                "before_decoded": {"x": decode(before["x"]), "y": decode(before["y"])},
                "after_decoded": {"x": decode(after["x"]), "y": decode(after["y"])},
                "message": "Кривая применена." if applied else
                    "Изменение не подтвердилось перечитыванием.",
            }, ensure_ascii=False, default=str)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"

    @mcp.tool()
    def set_device_name(device_id: int, name: str, note: str | None = None) -> str:
        """
        Переименовать устройство (и, при желании, изменить заметку).

        Параметры:
            device_id: идентификатор устройства.
            name:      новое название устройства.
            note:      необязательная заметка об устройстве.

        Безобидный способ проверить работу записи настроек.
        """
        try:
            settings = {"name": name}
            if note is not None:
                settings["individual_device_note"] = note
            client.update_device_settings(device_id=device_id, device_settings=settings)
            # Применение может занять до минуты (синхронизация с устройством).
            d = {}
            for attempt in range(12):
                time.sleep(5)
                d = _get_device(client, device_id)
                if d.get("name") == name:
                    break
            return json.dumps({
                "ok": d.get("name") == name,
                "device_id": device_id,
                "name_after": d.get("name"),
                "note_after": d.get("device_note"),
            }, ensure_ascii=False)
        except ZontAPIError as e:
            return f"Ошибка API: {e}"
