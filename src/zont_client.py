r"""
ZONT API Client
===============
Synchronous HTTP client for the ZONT cloud service REST API.

API documentation: https://zont-online.ru/api/docs/
Base URL:          https://my.zont.online/api/

Authentication:
    - Preferred: X-ZONT-Token header (obtain via get_authtoken or web UI)
    - Alternative: HTTP Basic Auth (login:password in Base64)

All requests use POST with JSON body and require the X-ZONT-Client header
containing the account email address.

Note on Windows MSIX installs of Claude Desktop:
    The app reads config from a virtualised path:
    %LOCALAPPDATA%\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Roaming\Claude\
    NOT from %APPDATA%\Claude\ — edit the file at the virtualised path.
"""

import base64
import logging
import os
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# Canonical API host. Both zont-online.ru and my.zont.online resolve to the same
# backend, but my.zont.online is the preferred hostname per the documentation.
BASE_URL = "https://my.zont.online/api"
# Узел веб-кабинета: только здесь работает запись настроек (update_device).
LK_BASE_URL = "https://lk.zont-online.ru/api"


class ZontAPIError(Exception):
    """Raised when the ZONT API returns an error or the HTTP request fails."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        response: dict | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.response = response


class UnsupportedDeviceError(ZontAPIError):
    """Операция не применима к этому типу прибора (запрос не отправлялся)."""


def is_legacy_thermostat(device: dict) -> bool:
    """Термостат ZONT предыдущего поколения (H-1/H-1V/H-2 и т.п.), не z3k.

    У таких приборов нет раздела z3k_config; настройки и состояние лежат
    прямо в полях устройства (thermostat_*, ot_*, thermometers, io).
    """
    if device.get("z3k_config"):
        return False
    caps = device.get("capabilities") or []
    return (
        device.get("widget_type") == "zth"
        or "has_thermostat" in caps
        or "thermostat_ext_modes_config" in device
    )


class ZontClient:
    """
    Synchronous ZONT API client.

    Typical usage:
        client = ZontClient.from_env()
        devices = client.get_devices()
    """

    def __init__(
        self,
        client_email: str,
        token: str | None = None,
        login: str | None = None,
        password: str | None = None,
        timeout: float = 30.0,
        cache_ttl: float = 30.0,
    ):
        self.client_email = client_email
        self.token = token
        self.login = login
        self.password = password
        self.timeout = timeout
        # Ограничение API ZONT: не более 1 запроса в секунду.
        import threading

        self._min_request_interval = 1.05
        self._last_request_time = 0.0
        self._rate_lock = threading.Lock()
        # Кэш ответа devices: без него каждый вызов инструмента качает полную
        # конфигурацию заново, а составные операции упираются в лимит 1 запрос/с.
        # Кэш инвалидируется ЛЮБОЙ операцией записи (см. _invalidate_devices_cache).
        self.cache_ttl = cache_ttl
        self._devices_cache: dict[bool, tuple[dict, float]] = {}
        self._cache_lock = threading.Lock()

    def _invalidate_devices_cache(self) -> None:
        """Сбросить кэш devices — вызывается после каждой операции записи."""
        with self._cache_lock:
            self._devices_cache.clear()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _throttle(self) -> None:
        """Соблюсти лимит API: не более одного запроса в секунду."""
        import time as _time

        with self._rate_lock:
            wait = self._last_request_time + self._min_request_interval - _time.monotonic()
            if wait > 0:
                _time.sleep(wait)
            self._last_request_time = _time.monotonic()

    def _headers(self, use_basic: bool = False) -> dict[str, str]:
        """Build request headers.

        Every ZONT API request must include X-ZONT-Client with the account email.
        Authentication is either token-based (preferred) or HTTP Basic.
        """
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
        """
        Send a POST request to the ZONT API.

        Args:
            method:    API method name (appended to BASE_URL, e.g. 'devices').
            body:      JSON-serialisable request payload. Defaults to {}.
            use_basic: Use HTTP Basic Auth instead of token.

        Returns:
            Parsed JSON response dict.

        Raises:
            ZontAPIError: On HTTP errors, network failures, or API-level errors.

        Special case:
            Response {"ok": false, "error": 0} means "no data available" — this is
            a normal condition (e.g. no history collected yet) and is returned as-is
            without raising an exception. Callers should check ok=False and handle it.
        """
        url = f"{BASE_URL}/{method}"
        payload = body or {}
        logger.debug("POST %s %s", url, payload)
        self._throttle()
        try:
            response = httpx.post(
                url,
                json=payload,
                headers=self._headers(use_basic=use_basic),
                timeout=self.timeout,
            )
        except httpx.RequestError as exc:
            raise ZontAPIError(f"Network error: {exc}") from exc

        if response.status_code == 403:
            raise ZontAPIError(
                "Access denied (403). The token may have been revoked.",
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
            # error=0 is a special ZONT code meaning "no data / empty result".
            # It is NOT an error condition — return the response so callers can
            # detect it and produce a meaningful message.
            if error_code == 0:
                return data
            error_msg = data.get("error_ui", data.get("error", "Unknown API error"))
            raise ZontAPIError(
                f"ZONT API error: {error_msg}",
                status_code=error_code,
                response=data,
            )

        return data

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    def get_authtoken(self) -> str:
        """
        POST /api/get_authtoken — obtain an auth token using login/password.

        The token is stored in self.token and returned. Save it to the
        ZONT_TOKEN environment variable to avoid re-authenticating on each run.
        """
        if not self.login or not self.password:
            raise ZontAPIError("get_authtoken requires login and password.")
        data = self._post("get_authtoken", use_basic=True)
        token = data.get("token")
        if not token:
            raise ZontAPIError("Server did not return a token.", response=data)
        self.token = token
        return token

    # ------------------------------------------------------------------
    # Device enumeration
    # ------------------------------------------------------------------

    def get_devices(self, load_io: bool = True) -> dict:
        """
        POST /api/devices — list all devices with configuration and live state.

        Ответ кэшируется на cache_ttl секунд (по умолчанию 30, настраивается
        переменной окружения ZONT_DEVICES_CACHE_TTL): повторные вызовы в течение
        срока не создают сетевых запросов. Любая операция записи (команды,
        save_z3k_config, update_device, set_io_port, set_guard) сбрасывает кэш.

        Args:
            load_io: When True, the response includes io['z3k-state'] (current
                     readings of all objects) and io['last-boiler-state'] (boiler
                     telemetry from the digital bus). Set False for config-only
                     requests to save bandwidth.

        Returns:
            Dict with 'devices' list. Each device contains:
              - id, name, device_type, serial, firmware_version
              - z3k_config: heating_circuits, wired_temperature_sensors,
                            boiler_adapters, radiosensors, analog_inputs,
                            guard_zones, commands
              - io (when load_io=True): z3k-state, last-boiler-state,
                            signal_strength, power_voltage
        """
        import time as _time

        with self._cache_lock:
            cached = self._devices_cache.get(load_io)
            if cached is not None and _time.monotonic() - cached[1] < self.cache_ttl:
                logger.debug("devices(load_io=%s): ответ из кэша", load_io)
                return cached[0]

        data = self._post("devices", {"load_io": load_io})

        with self._cache_lock:
            self._devices_cache[load_io] = (data, _time.monotonic())
        return data

    # ------------------------------------------------------------------
    # I/O control
    # ------------------------------------------------------------------

    def set_io_port(self, device_id: int, portname: str, port_type: str, value: Any) -> dict:
        """
        POST /api/set_io_port — set the value of a digital or analog output.

        Args:
            device_id: Target device ID.
            portname:  Port name from z3k_config (e.g. 'relay1', 'relay2').
            port_type: Port type: 'bool', 'temperature', 'auto-ignition', etc.
            value:     New value. For bool: True/False. For temperature: float.
        """
        result = self._post("set_io_port", {
            "device_id": device_id,
            "portname": portname,
            "type": port_type,
            "value": value,
        })
        self._invalidate_devices_cache()
        return result

    # ------------------------------------------------------------------
    # Heating control (z3k commands)
    # ------------------------------------------------------------------

    def _require_z3k(self, device_id: int, operation: str) -> None:
        """Не пускать z3k-команды/конфиг на термостаты предыдущего поколения.

        Сервер ZONT отвечает ok на любые тела, поэтому ошибочная z3k-запись
        на legacy-приборе не была бы видна. Неизвестное устройство не
        блокируется — решение остаётся за API.
        """
        devices = self.get_devices(load_io=False).get("devices", [])
        device = next((d for d in devices if d.get("id") == device_id), None)
        if device is not None and is_legacy_thermostat(device):
            model = device.get("visible_device_type") or (
                device.get("device_type") or {}).get("name")
            raise UnsupportedDeviceError(
                f"{operation} не отправлен: устройство {device_id} ({model}) — "
                "термостат предыдущего поколения без z3k. Команды и конфигурация "
                "z3k к нему не применимы; доступны инструменты чтения, изменение "
                "настроек — через веб-кабинет ZONT."
            )

    def send_z3k_command(
        self,
        device_id: int,
        command_name: str,
        object_id: int | None = None,
        command_args: dict | None = None,
        is_guaranteed: bool = True,
    ) -> dict:
        """
        POST /api/send_z3k_command — send a z3k command to a device.

        Wire format (verified against the live API 2026-10-25): all fields on
        the TOP level of the request body. The legacy nested form with a 'type'
        field is rejected by the server: "Missing argument 'command_name'".

        Command names actually executed by z3k firmware (extracted from the
        official web app lk.zont-online.ru):
            SelectHeatingMode           — activate a mode globally;
                                          object_id = mode_id,
                                          command_args = {"state": 1}
            SelectHeatingModeForCircuit — activate a mode in one circuit;
                                          object_id = circuit_id,
                                          command_args = {"mode_id": mode_id}
            TargetTemperature           — manual target temperature override;
                                          object_id = circuit_id,
                                          command_args = {"value": temp_float}
            SelectHeatingModeTemporary  — temporary mode for a duration;
                                          command_args = {"duration": ...}
            ResetHeatingModeTemporary   — cancel the temporary mode;
                                          command_args = None
            ChangeWebElementState, RunScenario, RestartDevice — other actions.

        The legacy names (update_heating_mode, update_target_temp, ...) are NOT
        valid: the server answers {"ok": true} but the device ignores them.

        Args:
            device_id:     Target device ID.
            command_name:  Command name from the list above.
            object_id:     Target object ID (circuit, mode, element), if any.
            command_args:  Command arguments dict, if the command takes any.
            is_guaranteed: If True, delivery is retried until acknowledged.
        """
        body: dict = {
            "device_id": device_id,
            "command_name": command_name,
            # Ключ command_args обязателен всегда, даже со значением null
            # (RunScenario и ResetHeatingModeTemporary передают null;
            # без ключа сервер отвечает «Missing argument 'command_args'»).
            "command_args": command_args,
            "is_guaranteed": is_guaranteed,
        }
        if object_id is not None:
            body["object_id"] = object_id
        self._require_z3k(device_id, f"send_z3k_command({command_name})")
        result = self._post("send_z3k_command", body)
        self._invalidate_devices_cache()
        return result

    def _post_lk(self, method: str, body: dict) -> dict:
        """POST на узел веб-кабинета lk.zont-online.ru/api/<method>.

        Отличается от _post(): другой базовый адрес и обработка ответа
        с error_ui. Авторизация — те же заголовки X-ZONT-Client/X-ZONT-Token.
        """
        url = f"{LK_BASE_URL}/{method}"
        self._throttle()
        try:
            response = httpx.post(
                url, json=body, headers=self._headers(), timeout=self.timeout,
            )
        except httpx.RequestError as exc:
            raise ZontAPIError(f"Network error: {exc}") from exc
        if response.status_code == 403:
            raise ZontAPIError("Access denied (403). The token may have been revoked.",
                               status_code=403)
        if response.status_code != 200:
            raise ZontAPIError(
                f"HTTP {response.status_code}: {response.text}",
                status_code=response.status_code,
            )
        data = response.json()
        if not data.get("ok", True):
            error_msg = data.get("error_ui", data.get("error", "Unknown API error"))
            raise ZontAPIError(f"ZONT API error: {error_msg}",
                               response=data)
        return data

    def update_device_settings(self, device_id: int, device_settings: dict) -> dict:
        """
        Изменить СКАЛЯРНЫЕ поля устройства (метод update_device).

        Реальный формат (проверен живой записью 2026-10-25):
        - Адрес: https://lk.zont-online.ru/api/update_device — ЗАПИСЬ работает
          только на этом узле (узел кабинета). Аналогичный метод my.zont.online
          формально отвечает ok, но настройки не применяет.
        - Авторизация: те же заголовки X-ZONT-Client + X-ZONT-Token.
        - Тело: плоское — поля настроек разворачиваются на верхний уровень
          рядом с device_id: {"device_id": 100000, "name": "Новое имя"}

        ВАЖНО (установлено обратным анализом веб-приложения 2026-10-25):
        метод применяет ТОЛЬКО скалярные поля верхнего уровня (name,
        individual_device_note и т.п.). Секции z3k_config
        (heating_circuits, heating_modes, датчики и прочие) через него
        НЕ применяются — сервер отвечает ok, но молча игнорирует.
        Для записи секций используйте save_z3k_config.

        ВНИМАНИЕ: сервер отвечает {"ok": true} на любые тела, включая
        нераспознанные, — подтверждением записи может быть только
        перечитывание конфигурации через get_devices.

        Args:
            device_id:      Device ID.
            device_settings: Dict of scalar settings; spread flat into the body.
        """
        body = {"device_id": device_id, **device_settings}
        logger.debug("POST update_device %s", {k: v for k, v in body.items() if k != "password"})
        result = self._post_lk("update_device", body)
        self._invalidate_devices_cache()
        return result

    def save_z3k_config(self, device_id: int, config: dict) -> dict:
        """
        Сохранить ПОЛНУЮ конфигурацию z3k_config (метод save_z3k_config).

        Единственный реально работающий способ записи секций конфигурации
        (contours, режимы, датчики, ПЗА-кривые...). Перехвачен из официального
        веб-приложения при сохранении формы настроек (2026-10-25): приложение
        отправляет ВЕСЬ объект z3k_config одним телом:
            POST https://lk.zont-online.ru/api/save_z3k_config
            {"device_id": 100000, "config": {…весь z3k_config…}}

        Правильный порядок применения (как в приложении):
        1) прочитать актуальный конфиг (get_devices);
        2) изменить нужные поля в своей копии;
        3) отправить конфиг ЦЕЛИКОМ этим методом;
        4) перечитать и сверить — сервер отвечает ok даже на неудачные тела.

        ВНИМАНИЕ: конфигурация содержит секреты устройства (password,
        usbpassword, wifi_settings и т.п.) — они пересылаются только на
        родственный сервер ZONT по HTTPS и не должны попадать в логи,
        документацию или архивы.

        Args:
            device_id: Device ID.
            config:    Полный объект z3k_config.
        """
        safe_keys = ("device", "heating_circuits", "heating_modes", "pzas",
                     "calibration_tables")
        logger.debug(
            "POST save_z3k_config device=%s sections=%s",
            device_id,
            sorted(k for k in config if k in safe_keys),
        )
        self._require_z3k(device_id, "save_z3k_config")
        result = self._post_lk("save_z3k_config",
                               {"device_id": device_id, "config": config})
        self._invalidate_devices_cache()
        return result

    # ------------------------------------------------------------------
    # Data archives
    # ------------------------------------------------------------------

    def generate_archive(
        self,
        device_id: int,
        mintime: int,
        maxtime: int,
        split_by: str = "days",
    ) -> dict:
        """
        POST /api/generate_archive — создать архив данных устройства.

        Args:
            device_id: Device ID.
            mintime:   Start of range, Unix timestamp (UTC).
            maxtime:   End of range, Unix timestamp (UTC).
            split_by:  Archive splitting, "days" per official docs.

        Returns: Response with archive identifier(s) for download_generated_archive.
        """
        return self._post("generate_archive", {
            "device_id": device_id,
            "mintime": mintime,
            "maxtime": maxtime,
            "split_by": split_by,
        })

    def download_generated_archive(self, archive_id: str) -> bytes:
        """
        GET /api/download_generated_archive — скачать созданный архив.

        The only GET method in the API; returns raw zip-archive bytes.

        Args:
            archive_id: Archive identifier from generate_archive response.

        Returns: Raw bytes of the zip archive.
        """
        url = f"{BASE_URL}/download_generated_archive"
        self._throttle()
        try:
            response = httpx.get(
                url,
                params={"archive_id": archive_id},
                headers={
                    "X-ZONT-Client": self.client_email,
                    **({"X-ZONT-Token": self.token} if self.token else {}),
                },
                timeout=self.timeout,
            )
        except httpx.RequestError as exc:
            raise ZontAPIError(f"Network error: {exc}") from exc
        if response.status_code != 200:
            raise ZontAPIError(
                f"HTTP {response.status_code}: {response.text[:200]}",
                status_code=response.status_code,
            )
        return response.content

    # ------------------------------------------------------------------
    # Custom controls
    # ------------------------------------------------------------------

    def send_command(self, device_id: int, command_id: int) -> dict:
        """
        POST /api/send_command — execute a user-defined custom control command.

        Custom controls are configured in the ZONT web UI under «Controls».
        The command_id corresponds to commands[].id inside custom_controls[].

        Note: This method returns ok=True immediately — delivery is NOT guaranteed.
              The command may be dropped if the device is offline.
        """
        result = self._post("send_command", {
            "device_id": device_id,
            "command_id": command_id,
        })
        self._invalidate_devices_cache()
        return result

    # ------------------------------------------------------------------
    # Security / guard zones
    # ------------------------------------------------------------------

    def set_guard(self, device_id: int, zone_id: int, enable: bool) -> dict:
        """
        POST /api/set_guard — arm or disarm a guard zone.

        Args:
            device_id: Target device ID.
            zone_id:   Guard zone ID from z3k_config.guard_zones[].id.
            enable:    True to arm, False to disarm.
        """
        result = self._post("set_guard", {
            "device_id": device_id,
            "zone_id": zone_id,
            "enable": enable,
        })
        self._invalidate_devices_cache()
        return result

    # ------------------------------------------------------------------
    # Historical data
    # ------------------------------------------------------------------

    def load_data(self, requests: list[dict]) -> dict:
        """
        POST /api/load_data — retrieve historical time-series data.

        A single HTTP call can fetch multiple data types for multiple devices.

        Request object fields:
            device_id:  (int) Device ID.
            data_types: (list[str]) One or more data type names.
            mintime:    (int) Start of range, Unix timestamp UTC.
            maxtime:    (int) End of range, Unix timestamp UTC.

        Supported data_types:
            z3k_temperature     — wired temperature sensor history
            z3k_radio_sensor    — radio sensor history (temp, humidity, battery, dbm)
            z3k_heating_circuit — heating circuit state history
            z3k_boiler_adapter  — boiler OpenTherm telemetry history
            z3k_analog_input    — analog input history (voltage, pressure)
            z3k_web_element     — custom control state history
            temperature         — legacy temperature (old devices)
            gps                 — GPS track (vehicle trackers)

        Response structure:
            {"ok": true, "responses": [{"device_id": ..., "<data_type>": {...}}]}

        Data format:
            Most z3k types return a dict keyed by object ID, where each value is
            a dict of named time series. Each series is a Delta-time Array:
                [[base_timestamp, value], [delta_ts, value], [delta_ts, value], ...]
            - First element: absolute Unix timestamp + absolute value
            - Subsequent elements: delta from previous timestamp + absolute value
            - Values are NOT deltas and are NOT multiplied by 100

        Special: z3k_boiler_adapter series 's' (status) contains lists of strings
            instead of numeric values, e.g. ['ch', 'fl'] meaning central heating
            active and flame on.

        Raises ZontAPIError for HTTP and API-level errors. Returns {"ok": false}
        dict (without raising) when error=0 (no data accumulated for this period).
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
        POST /api/raw_events — retrieve the device event journal.

        Events include: connectivity changes, temperature alerts, mode changes,
        power failures, guard zone triggers, and boiler errors.

        Args:
            device_id:    Device ID.
            mintime:      Range start, Unix timestamp UTC.
            maxtime:      Range end, Unix timestamp UTC.
            only:         If provided, return only these event types.
            except_types: If provided, exclude these event types.

        Falls back to load_data with type 'events' if raw_events returns 404
        (older API versions).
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
            if e.status_code == 404:
                logger.warning("raw_events returned 404, falling back to load_data...")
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
    # Factory method
    # ------------------------------------------------------------------

    @classmethod
    def from_env(cls) -> "ZontClient":
        """
        Create a ZontClient from environment variables.

        Required:
            ZONT_CLIENT_EMAIL — account email address

        Optional (at least one authentication method must be present):
            ZONT_TOKEN    — auth token (preferred, avoids login on each run)
            ZONT_LOGIN    — login for get_authtoken()
            ZONT_PASSWORD — password for get_authtoken()
        """
        email = os.environ.get("ZONT_CLIENT_EMAIL", "")
        if not email:
            raise ZontAPIError("Environment variable ZONT_CLIENT_EMAIL is not set.")
        try:
            cache_ttl = float(os.environ.get("ZONT_DEVICES_CACHE_TTL", "30"))
        except ValueError:
            cache_ttl = 30.0
        return cls(
            client_email=email,
            token=os.environ.get("ZONT_TOKEN"),
            login=os.environ.get("ZONT_LOGIN"),
            password=os.environ.get("ZONT_PASSWORD"),
            cache_ttl=cache_ttl,
        )
