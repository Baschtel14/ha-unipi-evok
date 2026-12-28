"""Minimal async Evok client (REST + WebSocket helpers)."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
import logging
import re
from typing import Any

import aiohttp

from .const import DEV_ALIASES, DEV_DEVICE_INFO, DEV_MODBUS_SLAVE

_LOGGER = logging.getLogger(__name__)

Key = tuple[str, str]


class EvokError(Exception):
    """Generic Evok error."""


class EvokConnectionError(EvokError):
    """Device not reachable."""


class EvokAuthError(EvokError):
    """Token missing, wrong or read-only."""


def normalize_dev(dev: str) -> str:
    """Map legacy Evok 2 device names to Evok 3 names."""
    return DEV_ALIASES.get(dev, dev)


def record_key(rec: dict[str, Any]) -> Key | None:
    """Return the (dev, circuit) key of a record."""
    if "dev" not in rec or "circuit" not in rec:
        return None
    return normalize_dev(str(rec["dev"])), str(rec["circuit"])


def parse_records(payload: Any) -> list[dict[str, Any]]:
    """Extract device records from any Evok payload shape."""
    if isinstance(payload, dict):
        if "dev" in payload:
            return [payload] if "circuit" in payload else []
        for key in ("data", "devices"):
            if key in payload:
                return parse_records(payload[key])
        return []
    if isinstance(payload, list):
        out: list[dict[str, Any]] = []
        for item in payload:
            out.extend(parse_records(item))
        return out
    return []


async def _error_message(resp: aiohttp.ClientResponse) -> str:
    """Return the reason Evok gives for a refused request."""
    try:
        errors = (await resp.json(content_type=None))["errors"]
        return ", ".join(str(error) for error in errors.values())
    except (ValueError, KeyError, TypeError, AttributeError):
        return f"HTTP {resp.status}"


def has_pwm(rec: dict[str, Any]) -> bool:
    """Return if a digital output supports PWM."""
    return "PWM" in (rec.get("modes") or ())


def controller_info(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Return the device_info record of the controller itself.

    Evok also has a device_info record per extension, its circuit is the name
    of the Modbus unit.
    """
    records = list(records)
    units = {rec.get("circuit") for rec in records if rec.get("dev") == DEV_MODBUS_SLAVE}
    for rec in records:
        if rec.get("dev") == DEV_DEVICE_INFO and rec.get("circuit") not in units:
            return rec
    return {}


def controller_name(records: Iterable[dict[str, Any]], host: str) -> str:
    """Return the name of the controller, e.g. Unipi M203 SN87.

    The entity IDs start with it, so it has the address only without a serial number.
    """
    if (unique_id := controller_id(records)) is None:
        return f"Unipi ({host})"
    model, serial = unique_id.upper().rsplit("-SN", 1)
    return f"Unipi {model} SN{serial}"


def controller_id(records: Iterable[dict[str, Any]]) -> str | None:
    """Return the host name Unipi OS gives the controller, e.g. m203-sn87.

    It has the model and the serial number, so it identifies the controller.
    """
    info = controller_info(records)
    model, serial = info.get("model"), info.get("sn")
    if not serial or not model or model == "unknown":
        return None
    serial = str(serial)
    # New serial numbers have 10 digits, Evok drops a leading zero
    if len(serial) == 9:
        serial = f"0{serial}"
    return f"{model}-sn{serial}".lower()


def is_controller_id(value: str | None) -> bool:
    """Return if a value is an ID made of model and serial number."""
    return re.fullmatch(r"[\w-]+-sn\d+", value or "") is not None


class EvokClient:
    """Talk to an Evok 3.x instance."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        port: int,
        token: str | None = None,
        ssl: bool = False,
    ) -> None:
        self.session = session
        self.host = host
        self.port = port
        self._token = token or None
        self._ssl = ssl
        self._prefix: str | None = None

    @property
    def base_url(self) -> str:
        return f"{'https' if self._ssl else 'http'}://{self.host}:{self.port}"

    @property
    def web_url(self) -> str:
        """Return the address of the web interface (evok-web).

        Its web server uses the default ports and also passes on the API, so a
        connection by HTTPS already goes through it.
        """
        return self.base_url if self._ssl else f"http://{self.host}"

    @property
    def ws_url(self) -> str:
        return f"{'wss' if self._ssl else 'ws'}://{self.host}:{self.port}/ws"

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"} if self._token else {}

    async def _request(self, method: str, path: str, body: Any = None) -> Any:
        prefixes = [self._prefix] if self._prefix else ["json", "rest"]
        for prefix in prefixes:
            url = f"{self.base_url}/{prefix}/{path}"
            try:
                async with asyncio.timeout(10):
                    async with self.session.request(
                        method, url, json=body, headers=self.headers
                    ) as resp:
                        if resp.status in (401, 403):
                            raise EvokAuthError(f"HTTP {resp.status}")
                        if resp.status == 404:
                            continue
                        if resp.status in (400, 409, 503):
                            raise EvokError(await _error_message(resp))
                        resp.raise_for_status()
                        data = await resp.json(content_type=None)
            except EvokError:
                raise
            except ValueError:
                continue
            except (aiohttp.ClientConnectionError, TimeoutError) as err:
                raise EvokConnectionError(str(err)) from err
            except aiohttp.ClientError as err:
                raise EvokError(str(err)) from err
            self._prefix = prefix
            return data
        raise EvokError(f"Endpoint {path} not found")

    async def async_get_all(self) -> list[dict[str, Any]]:
        """Return all device records."""
        return parse_records(await self._request("GET", "all"))

    async def async_get_version(self) -> str | None:
        """Return the Evok version, or None if the instance does not tell it."""
        try:
            async with asyncio.timeout(10):
                async with self.session.get(
                    f"{self.base_url}/version", headers=self.headers
                ) as resp:
                    if resp.status != 200:
                        return None
                    text = (await resp.text()).strip()
        except (aiohttp.ClientError, TimeoutError, UnicodeDecodeError) as err:
            _LOGGER.debug("Could not read the Evok version: %s", err)
            return None
        match = re.fullmatch(r"v?(\d[\w.+~-]{0,40})", text)
        return match[1] if match else None

    async def async_set(
        self, dev: str, circuit: str, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Set parameters of a circuit, return its new state if Evok tells it."""
        data = await self._request("POST", f"{dev}/{circuit}", params)
        result = data.get("result") if isinstance(data, dict) else None
        return result if isinstance(result, dict) else {}
