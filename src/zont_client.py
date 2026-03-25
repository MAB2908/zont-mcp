"""
ZONT API Client
Клиент для работы с REST API сервиса ZONT.

Документация API: https://zont-online.ru/api/docs/
Базовый адрес:    https://my.zont.online/api/

Версия: 1.0.3
Изменения:
  - BASE_URL: my.zont.online (канонический хост)
  - load_data: {"requests": [...]} с полем data_types (массив строк) — по документации
  - get_events: реализован через /api/raw_events (отдельный метод, не load_data)
  - data_types для z3k: z3k_temperature, z3k_radio_sensor, z3k_heating_circuit, z3k_web_element
"""

import os
import base64
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

BASE_URL = "https://my.zont.online/api"


class ZontAPIError(Exception):
    """Ошибка API ZONT."""
    def __init__(self, message: str, status_code: int | None = None, response: dict | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.response = response


class ZontClient:
    """Синхронный клиент ZONT API."""

    def __init__(
        self,
        client_email: str,
        token: str | None = None,
        login: str | None = None,
        password: str | None = None,
        timeout: float = 30.0,
    ):
        self.client_email = client_email
        self.token = token
        self.login = login
        self.password = password
        self.timeout = timeout

    def _headers(self, use_basic: bool = False) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "X-ZONT-Client": self.client_email,
        }
        if use_basic:
            creds = base64.b64encode(f"{self.login}:{self.password}".encode()).decode()
            headers["Authorization"] = f"Basic {creds}"
        elif self.token:
            headers["X-ZONT-Token"] = self.token
        return headers

    def _post(self, method: str, body: dict | None = None, use_basic: bool = False) -> dict:
        url = f"{BASE_URL}/{method}"
        payload = body or {}
        logger.debug("POST %s %s", url, payload)
        try:
            response = httpx.post(
                url,
                json=payload,
                headers=self._headers(use_basic=use_basic),
                timeout=self.timeout,
            )
        except httpx.RequestError as exc:
            raise ZontAPIError(f"Ошибка сети: {exc}") from exc

        if response.status_code == 403:
            raise ZontAPIError(
                "Доступ запрещён (403). Токен мог быть отозван.",
                status_code=403,
            )
        if response.status_code != 200:
            raise ZontAPIError(
                f"HTTP {response.status_code}: {response.text}",
                status_code=response.status_code,
            )

        data = response.json()
        if not data.get("ok", True):
            error_code = data.get("error", data.get("code"))
            if error_code == 0:
                return data
            error_msg = data.get("error_ui", data.get("error", "Неизвестная ошибка API"))
            raise ZontAPIError(f"ZONT API вернул ошибку: {error_msg}", response=data)
        return data

    # ------------------------------------------------------------------
    # Авторизация
    # ------------------------------------------------------------------

    def get_authtoken(self) -> str:
        """POST /api/get_authtoken — получить токен по логину/паролю (Basic Auth)."""
        if not self.login or not self.password:
            raise ZontAPIError("Для get_authtoken необходимо указать login и password.")
        data = self._post("get_authtoken", use_basic=True)
        token = data.get("token")
        if not token:
            raise ZontAPIError("Сервер не вернул токен.", response=data)
        self.token = token
        return token

    # ------------------------------------------------------------------
    # Устройства
    # ------------------------------------------------------------------

    def get_devices(self, load_io: bool = True) -> dict:
        """POST /api/devices — список устройств с конфигурацией и состояниями."""
        return self._post("devices", {"load_io": load_io})

    # ------------------------------------------------------------------
    # Управление входами/выходами
    # ------------------------------------------------------------------

    def set_io_port(self, device_id: int, portname: str, port_type: str, value: Any) -> dict:
        """POST /api/set_io_port — управление входом/выходом."""
        return self._post("set_io_port", {
            "device_id": device_id,
            "portname": portname,
            "type": port_type,
            "value": value,
        })

    # ------------------------------------------------------------------
    # Управление отоплением (z3k)
    # ------------------------------------------------------------------

    def send_z3k_command(self, device_id: int, command: dict, is_guaranteed: bool = True) -> dict:
        """
        POST /api/send_z3k_command — команда z3k-контроллеру.

        Типы команд:
            update_heating_mode       — сменить режим контура
            update_heating_mode_all   — сменить режим всех контуров
            update_target_temp        — временная коррекция температуры
            update_dhw_target_temp    — температура ГВС
            update_mode_target_temp   — изменить температуру режима
        """
        return self._post("send_z3k_command", {
            "device_id": device_id,
            "command": command,
            "is_guaranteed": is_guaranteed,
        })

    def update_device_settings(self, device_id: int, settings: dict) -> dict:
        """POST /api/update_device_settings — настройки (для старых моделей H-1, H-2)."""
        return self._post("update_device_settings", {
            "device_id": device_id,
            "settings": settings,
        })

    # ------------------------------------------------------------------
    # Пользовательские команды
    # ------------------------------------------------------------------

    def send_command(self, device_id: int, command_id: int) -> dict:
        """POST /api/send_command — пользовательская команда (custom_controls)."""
        return self._post("send_command", {
            "device_id": device_id,
            "command_id": command_id,
        })

    # ------------------------------------------------------------------
    # Охрана
    # ------------------------------------------------------------------

    def set_guard(self, device_id: int, zone_id: int, enable: bool) -> dict:
        """POST /api/set_guard — управление охранной зоной."""
        return self._post("set_guard", {
            "device_id": device_id,
            "zone_id": zone_id,
            "enable": enable,
        })

    # ------------------------------------------------------------------
    # История данных
    # ------------------------------------------------------------------

    def load_data(self, requests: list[dict]) -> dict:
        """
        POST /api/load_data — история данных устройств.

        Формат согласно официальной документации:
        {
          "requests": [
            {
              "device_id": <int>,
              "data_types": ["z3k_temperature"],  # массив строк
              "mintime": <int>,                    # Unix timestamp UTC
              "maxtime": <int>                     # Unix timestamp UTC
            }
          ]
        }

        Поддерживаемые типы в data_types:
            z3k_temperature     — история температур датчиков
            z3k_radio_sensor    — история радиодатчиков
            z3k_heating_circuit — история состояний контуров
            z3k_web_element     — история элементов управления
            temperature         — температура (старые устройства)
            events              — события (старые устройства)
            gps                 — GPS-трек
        """
        return self._post("load_data", {"requests": requests})

    def get_events(
        self,
        device_id: int,
        mintime: int,
        maxtime: int,
        only: list[str] | None = None,
        except_types: list[str] | None = None,
    ) -> dict:
        """
        POST /api/raw_events — журнал событий устройства за период.

        Согласно официальной документации, журнал событий получается через
        отдельный метод /api/raw_events (не get_events, не через load_data).

        Параметры:
            device_id:    ID устройства.
            mintime:      начало периода, Unix timestamp UTC.
            maxtime:      конец периода, Unix timestamp UTC.
            only:         фильтр: только эти типы событий (например, ["GuardOn", "GuardOff"]).
            except_types: фильтр: исключить эти типы событий.
        """
        body: dict = {
            "device_id": device_id,
            "mintime": mintime,
            "maxtime": maxtime,
        }
        if only:
            body["only"] = only
        if except_types:
            body["except"] = except_types

        try:
            return self._post("raw_events", body)
        except ZontAPIError as e:
            # Если raw_events недоступен — пробуем через load_data с типом events
            if e.status_code == 404:
                logger.warning("raw_events вернул 404, пробую через load_data...")
                data = self._post("load_data", {"requests": [{
                    "device_id": device_id,
                    "data_types": ["events"],
                    "mintime": mintime,
                    "maxtime": maxtime,
                }]})
                events = []
                for resp in data.get("responses", []):
                    events.extend(resp.get("events", []))
                return {"ok": True, "events": events}
            raise

    # ------------------------------------------------------------------
    # GPS
    # ------------------------------------------------------------------

    def get_path(self, device_id: int, mintime: int, maxtime: int) -> dict:
        """POST /api/path — GPS-трек (для автомобильных устройств)."""
        return self._post("path", {
            "device_id": device_id,
            "mintime": mintime,
            "maxtime": maxtime,
        })

    # ------------------------------------------------------------------
    # Фабричный метод из переменных окружения
    # ------------------------------------------------------------------

    @classmethod
    def from_env(cls) -> "ZontClient":
        """
        Создать клиент из переменных окружения:
            ZONT_CLIENT_EMAIL — email (обязательно)
            ZONT_TOKEN        — токен (предпочтительно)
            ZONT_LOGIN        — логин (для get_authtoken)
            ZONT_PASSWORD     — пароль (для get_authtoken)
        """
        email = os.environ.get("ZONT_CLIENT_EMAIL", "")
        if not email:
            raise ZontAPIError("Переменная окружения ZONT_CLIENT_EMAIL не задана.")
        return cls(
            client_email=email,
            token=os.environ.get("ZONT_TOKEN"),
            login=os.environ.get("ZONT_LOGIN"),
            password=os.environ.get("ZONT_PASSWORD"),
        )
