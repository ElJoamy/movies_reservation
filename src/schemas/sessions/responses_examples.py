from typing import Any

from src.schemas.common.examples import Examples, example

_COMPUTER: dict[str, Any] = {
    "id": "0b0d4f0e-8f0c-4d0a-8a33-2f4c9d6b1e20",
    "current": True,
    "ip_address": "203.0.113.7",
    "country_code": "BO",
    "country": "Bolivia",
    "city": "Cochabamba",
    "device_type": "pc",
    "os": "Windows 10",
    "client": "Chrome 143.0.0",
    "created_at": "2030-05-18T15:04:05Z",
    "last_refreshed_at": "2030-05-18T15:19:05Z",
    "expires_at": "2030-06-17T15:19:05Z",
}
_PHONE = _COMPUTER | {
    "id": "7d2e9a41-c5b8-4e63-b0f7-94a1d3c8e652",
    "current": False,
    "ip_address": "198.51.100.24",
    "device_type": "mobile",
    "os": "Android 16",
    "client": "Chrome Mobile 143.0.0",
}
_UNKNOWN = _PHONE | {
    "id": "c94f0b17-3a6d-4d28-9e5c-60b7f2a1d8e3",
    "country_code": None,
    "country": None,
    "city": None,
    "device_type": None,
    "os": None,
    "client": None,
}

LIST_SESSIONS_EXAMPLES: Examples = {
    "one": example("Only this device", "Sessions retrieved", [_COMPUTER]),
    "several": example(
        "Several devices, one without place or device data",
        "Sessions retrieved",
        [_COMPUTER, _PHONE, _UNKNOWN],
    ),
}
REVOKE_OTHERS_EXAMPLES: Examples = {
    "closed": example("Two sessions closed", "Sessions closed", {"revoked": 2}),
    "none": example("There were no others", "Sessions closed", {"revoked": 0}),
}
