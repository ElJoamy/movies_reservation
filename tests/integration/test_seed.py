import pytest

from src.cli import seed_admin, seed_demo
from src.config.database import get_session_factory
from src.config.settings import SeedSettings
from tests.conftest import PASSWORD, Client


def _settings(**values: str) -> SeedSettings:
    return SeedSettings(_env_file=None, **values)  # type: ignore[arg-type]


async def test_seed_creates_one_admin_who_can_log_in(anonymous: Client) -> None:
    settings = _settings(email="root@example.com", password=PASSWORD)
    async with get_session_factory()() as session:
        first = await seed_admin(session, settings)
        second = await seed_admin(session, settings)

    anonymous.email = "root@example.com"
    await anonymous.login()

    assert first == "Initial admin created"
    assert "already exists" in second
    assert (await anonymous.data("GET", "/users/me"))["role"] == "admin"


async def test_seed_needs_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("SEED_ADMIN_EMAIL", "SEED_ADMIN_PASSWORD"):
        monkeypatch.delenv(name, raising=False)

    async with get_session_factory()() as session:
        with pytest.raises(ValueError, match="SEED_ADMIN_EMAIL"):
            await seed_admin(session, _settings())


async def test_demo_data_is_created_once(user: Client) -> None:
    async with get_session_factory()() as session:
        await seed_demo(session)
        assert "skipped" in await seed_demo(session)

    showtimes = await user.data("GET", "/showtimes")

    assert showtimes["meta"]["total_items"] == 21
