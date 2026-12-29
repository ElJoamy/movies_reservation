"""Git and the image never contain a secret, and Compose uses real settings."""

import re
import subprocess
from pathlib import Path
from typing import Any

import yaml
from pydantic_settings import BaseSettings

from src.config import settings

ROOT = Path(__file__).parents[2]
PRIVATE = [".env", ".env.production", ".env.backup", "logs/app.log", "logs/app.log.1"]


def test_git_ignores_secrets_and_not_code(tmp_path: Path) -> None:
    code = [
        path.relative_to(ROOT).as_posix()
        for folder in ("src", "scripts", "alembic", "tests", "docs")
        for path in (ROOT / folder).rglob("*")
        if path.is_file() and path.suffix != ".pyc" and path.name != ".DS_Store"
    ]
    # Another repository, so that the global state of this one does not matter.
    (tmp_path / ".gitignore").write_text((ROOT / ".gitignore").read_text())
    subprocess.run(["git", "init", "--quiet"], cwd=tmp_path, check=True)
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", "--stdin"],
        cwd=tmp_path,
        input="\n".join([*PRIVATE, *code, ".env.example", "uv.lock"]),
        capture_output=True,
        text=True,
    )

    assert result.stdout.splitlines() == PRIVATE


def test_the_image_only_receives_listed_files() -> None:
    lines = (ROOT / ".dockerignore").read_text().splitlines()
    rules = [line for line in lines if line and not line.startswith("#")]

    assert rules[0] == "*"
    assert {rule for rule in rules if rule.startswith("!")} == {
        "!pyproject.toml",
        "!uv.lock",
        "!alembic.ini",
        "!alembic",
        "!src",
    }


COMPOSE_TEXT = (ROOT / "docker-compose.yml").read_text()
COMPOSE: dict[str, Any] = yaml.safe_load(COMPOSE_TEXT)


def test_compose_only_uses_real_settings_from_env() -> None:
    known = {
        f"{group.model_config['env_prefix']}{field}".upper()
        for group in vars(settings).values()
        if isinstance(group, type) and issubclass(group, BaseSettings)
        for field in group.model_fields
    }

    assert set(re.findall(r"\$\{(\w+)", COMPOSE_TEXT)) <= known
    for service in COMPOSE["services"].values():
        assert service["env_file"] == ".env"
        assert set(service["environment"]) <= known


def test_the_database_is_external_and_only_changed_on_demand() -> None:
    services = COMPOSE["services"]

    assert set(services) == {"api", "migrate", "seed"}
    assert "profiles" not in services["api"]
    assert services["migrate"]["profiles"] == services["seed"]["profiles"] == ["tools"]


def test_only_this_computer_reaches_the_container() -> None:
    for service in COMPOSE["services"].values():
        assert all(port.startswith("127.0.0.1:") for port in service.get("ports", []))
