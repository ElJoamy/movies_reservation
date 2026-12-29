"""`.env.example` lists exactly the variables that the code reads."""

from pathlib import Path

from pydantic_settings import BaseSettings

from src.config import settings

EXAMPLE = Path(__file__).parents[2] / ".env.example"


def test_example_matches_the_settings() -> None:
    expected = {
        f"{group.model_config['env_prefix']}{field}".upper()
        for group in vars(settings).values()
        if isinstance(group, type)
        and issubclass(group, BaseSettings)
        and group is not BaseSettings
        for field in group.model_fields
    }
    documented = {
        line.split("=", 1)[0]
        for line in EXAMPLE.read_text().splitlines()
        if line and not line.startswith("#")
    }

    assert documented == expected
