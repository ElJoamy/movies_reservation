import stat
from pathlib import Path

import pytest
from dotenv import dotenv_values

from scripts.setup_local import create_env_file
from src.config.settings import PROJECT_ROOT, DatabaseSettings, JwtSettings
from src.schemas.auth.requests import RegisterRequest
from tests.conftest import registration

MYSQL_PASSWORD = "it's $a \\ password"


def test_env_file_is_created_once_with_generated_secrets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    example = (PROJECT_ROOT / ".env.example").read_text()
    (tmp_path / ".env.example").write_text(example)
    monkeypatch.setenv("DB_PASSWORD", MYSQL_PASSWORD)

    assert create_env_file(tmp_path)
    assert not create_env_file(tmp_path)

    created = tmp_path / ".env"
    for name in ("DB_PASSWORD", "JWT_SECRET"):
        monkeypatch.delenv(name)
    database = DatabaseSettings(_env_file=created)
    jwt = JwtSettings(_env_file=created)
    values = dotenv_values(created)
    assert stat.S_IMODE(created.stat().st_mode) == 0o600
    assert database.password.get_secret_value() == MYSQL_PASSWORD
    assert jwt.secret.get_secret_value() not in example
    # The generated admin must pass the rules of registration.
    RegisterRequest(
        **registration(
            email=values["SEED_ADMIN_EMAIL"], password=values["SEED_ADMIN_PASSWORD"]
        )
    )
