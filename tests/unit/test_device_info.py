from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import Request

from src.config.settings import get_geoip_settings
from src.utils import device_info

CHROME = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/143.0.0.0 Safari/537.36"
)
IPAD = (
    "Mozilla/5.0 (iPad; CPU OS 16_6 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1"
)
BOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"


def _request(user_agent: str | None, host: str | None = "203.0.113.7") -> Request:
    headers = [(b"user-agent", user_agent.encode())] if user_agent else []
    client = (host, 5000) if host else None
    return Request({"type": "http", "headers": headers, "client": client})


@pytest.mark.parametrize(
    ("user_agent", "device", "system", "client"),
    [
        (CHROME, "pc", "Windows", "Chrome"),
        (IPAD, "tablet", "iOS", "Mobile Safari"),
        (BOT, "bot", None, "Googlebot"),
        (None, None, None, None),
    ],
)
def test_the_device_comes_from_the_user_agent(
    user_agent: str | None, device: str | None, system: str | None, client: str | None
) -> None:
    info = device_info.get_device_info(_request(user_agent))

    assert info.device_type == device
    assert info.client_name == client
    assert info.os_name == system
    assert info.country is None


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("::ffff:203.0.113.7", "203.0.113.7"),
        ("2001:db8::1", "2001:db8::1"),
        ("testclient", None),
        (None, None),
    ],
)
def test_only_addresses_are_stored(host: str | None, expected: str | None) -> None:
    assert device_info.get_device_info(_request(CHROME, host)).ip_address == expected


class _Reader:
    def get(self, address: str) -> Any:
        return {
            "203.0.113.7": {
                "country": {"iso_code": "BO", "names": {"en": "Bolivia"}},
                "city": {"names": {"en": "Cochabamba"}},
            },
            "203.0.113.8": {"country": {"iso_code": "BO"}},
        }.get(address)


def test_the_place_comes_from_the_local_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(device_info, "_geoip_reader", _Reader)

    known = device_info.locate("203.0.113.7")
    assert (known.country_code, known.country, known.city) == (
        "BO",
        "Bolivia",
        "Cochabamba",
    )
    assert device_info.locate("203.0.113.8").city is None
    assert device_info.locate("192.0.2.1") == device_info.Location()


@pytest.fixture
def broken_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    file = tmp_path / "GeoLite2-City.mmdb"
    file.write_text("not a database")
    monkeypatch.setenv("GEOIP_DATABASE_PATH", str(file))
    get_geoip_settings.cache_clear()
    device_info._geoip_reader.cache_clear()
    yield
    get_geoip_settings.cache_clear()
    device_info._geoip_reader.cache_clear()


def test_a_broken_location_file_does_not_stop_logins(broken_database: None) -> None:
    assert device_info.locate("203.0.113.7") == device_info.Location()
