import re
import unicodedata
from functools import cache
from importlib.resources import files

_SPECIAL = re.compile(r'[!@#$%^&*(),.?":{}|<>_\-+=]')


@cache
def disposable_domains() -> frozenset[str]:
    resource = files("src.resources").joinpath("disposable_email_domains.txt")
    return frozenset(resource.read_text(encoding="utf-8").split())


def check_email_domain(email: str) -> str:
    if email.rpartition("@")[2].lower() in disposable_domains():
        raise ValueError("Disposable email addresses are not allowed")
    return email.lower()


def _has_sequential_digits(value: str) -> bool:
    for first, second, third in zip(value, value[1:], value[2:], strict=False):
        if all(char in "0123456789" for char in (first, second, third)):
            steps = {int(second) - int(first), int(third) - int(second)}
            if steps in ({1}, {-1}):
                return True
    return False


def check_password_strength(password: str) -> str:
    if not re.search(r"[A-Z]", password):
        raise ValueError("Password must contain an uppercase letter")
    if not re.search(r"[a-z]", password):
        raise ValueError("Password must contain a lowercase letter")
    if not re.search(r"[0-9]", password):
        raise ValueError("Password must contain a number")
    if not _SPECIAL.search(password):
        raise ValueError("Password must contain a special character")
    if _has_sequential_digits(password):
        raise ValueError("Password must not contain sequential digits such as 123")
    return password


# Emojis and some alphabets need these two invisible characters to join letters.
_JOINERS = "\u200c\u200d"


def check_visible_text(value: str, allowed: str = "") -> str:
    """Hidden characters make two different names look the same."""
    kinds = {
        unicodedata.category(char) for char in value if char not in _JOINERS + allowed
    }
    if kinds & {"Cc", "Cf"}:
        raise ValueError("Hidden or control characters are not allowed")
    if not any(kind[0] in "LNPS" for kind in kinds):
        raise ValueError("Write at least one visible character")
    return value
