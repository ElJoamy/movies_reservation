"""Device and approximate location of a request, recorded on each session."""

import ipaddress
from dataclasses import dataclass
from functools import cache
from typing import Any

import maxminddb
from fastapi import Request
from user_agents import parse as parse_user_agent

from src.config.settings import get_geoip_settings, get_log_settings
from src.utils.logger import setup_logger

logger = setup_logger(__name__, get_log_settings())


@dataclass(frozen=True, slots=True)
class Location:
    country_code: str | None = None
    country: str | None = None
    city: str | None = None


@dataclass(frozen=True, slots=True)
class DeviceInfo:
    """Field names match the `user_sessions` columns."""

    ip_address: str | None
    country_code: str | None
    country: str | None
    city: str | None
    user_agent: str | None
    device_type: str | None
    os_name: str | None
    os_version: str | None
    client_name: str | None
    client_version: str | None


@cache
def _geoip_reader() -> maxminddb.Reader | None:
    path = get_geoip_settings().database_path
    if path is None:
        return None
    try:
        return maxminddb.open_database(path)
    except (OSError, maxminddb.InvalidDatabaseError) as error:
        logger.error("GeoIP database unavailable: type=%s", type(error).__name__)
        return None


def _english_name(record: dict[str, Any], key: str) -> str | None:
    name = record.get(key, {}).get("names", {}).get("en")
    return name[:100] if isinstance(name, str) else None


def locate(ip_address: str | None) -> Location:
    """Resolve an IP with the local GeoLite2 file; IPs never leave the server."""
    reader = _geoip_reader()
    if reader is None or ip_address is None:
        return Location()
    try:
        record: Any = reader.get(ip_address)
    except ValueError:
        return Location()
    if not isinstance(record, dict):
        return Location()
    return Location(
        country_code=record.get("country", {}).get("iso_code"),
        country=_english_name(record, "country"),
        city=_english_name(record, "city"),
    )


def client_ip(request: Request) -> str | None:
    """Peer address; X-Forwarded-For is applied only for APP_TRUSTED_PROXIES."""
    host = request.client.host if request.client else None
    try:
        address = ipaddress.ip_address(host or "")
    except ValueError:
        return None
    # Dual-stack sockets report IPv4 clients as ::ffff:a.b.c.d.
    return str(getattr(address, "ipv4_mapped", None) or address)


def _device_type(agent: Any) -> str | None:
    for name in ("bot", "tablet", "mobile", "pc"):
        if getattr(agent, f"is_{name}"):
            return name
    return None


def _known(family: str) -> str | None:
    """`Other` is how the parser says that it does not know."""
    return None if family == "Other" else family[:100] or None


def get_device_info(request: Request) -> DeviceInfo:
    # Truncated before parsing to bound the cost of the regular expressions.
    header = request.headers.get("user-agent", "")[:512]
    agent = parse_user_agent(header)
    ip_address = client_ip(request)
    location = locate(ip_address)
    return DeviceInfo(
        ip_address=ip_address,
        country_code=location.country_code,
        country=location.country,
        city=location.city,
        user_agent=header or None,
        device_type=_device_type(agent),
        os_name=_known(agent.os.family),
        os_version=(agent.os.version_string or "")[:50] or None,
        client_name=_known(agent.browser.family),
        client_version=(agent.browser.version_string or "")[:50] or None,
    )
