"""The README says the truth about settings, endpoints, pages and files."""

import re
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr
from pydantic.fields import FieldInfo
from pydantic_settings import BaseSettings

from src.app import create_app
from src.config import settings
from src.schemas.docs.arazzo import build_arazzo_document
from src.schemas.docs.openapi import build_openapi

ROOT = Path(__file__).parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
GROUPS = [
    group
    for group in vars(settings).values()
    if isinstance(group, type)
    and issubclass(group, BaseSettings)
    and group is not BaseSettings
]


def _default(field: FieldInfo) -> str:
    if field.is_required():
        return "**required**"
    value: Any = field.get_default(call_default_factory=True)
    if isinstance(value, SecretStr):
        value = value.get_secret_value()
    if isinstance(value, bool):
        value = str(value).lower()
    if isinstance(value, list):
        value = ",".join(value)
    return "empty" if value is None else f"`{value}`"


def _limits(field: FieldInfo) -> str:
    names = {"ge": "min", "le": "max"}
    found = [
        f"{names[key]} {getattr(item, key)}"
        for key in names
        for item in field.metadata
        if isinstance(getattr(item, key, None), int)
    ]
    return f" ({', '.join(found)})" if found else ""


def setting_rows(group: type[BaseSettings]) -> list[str]:
    prefix = group.model_config["env_prefix"]
    return [
        f"| `{prefix}{name.upper()}` | {_default(field)} "
        f"| {field.description}{_limits(field)} |"
        for name, field in group.model_fields.items()
    ]


@pytest.mark.parametrize("group", GROUPS, ids=lambda group: group.__name__)
def test_every_setting_has_its_real_default_and_limits(
    group: type[BaseSettings],
) -> None:
    assert [row for row in setting_rows(group) if row not in README] == []


def endpoint_rows() -> list[str]:
    access = dict(
        re.findall(
            r"(?m)^\| `(\w+ /\S*)` \| (\w+) \|",
            (ROOT / "docs/API.md").read_text(encoding="utf-8"),
        )
    )
    rows = []
    for path, methods in build_openapi(create_app())["paths"].items():
        for method, operation in methods.items():
            name = method.upper()
            purpose = operation["summary"].removesuffix(" (admin)")
            who = access[f"{name} {path.removeprefix('/api/v1')}"]
            rows.append(f"| {name} | `{path}` | {purpose} | {who} |")
    return rows


def test_the_endpoints_are_exactly_those_of_the_api() -> None:
    listed = re.findall(r"(?m)^\| (?:GET|POST|PUT|PATCH|DELETE) \| .*$", README)
    assert sorted(listed) == sorted(endpoint_rows())


def test_every_workflow_is_listed() -> None:
    workflows = build_arazzo_document("Movies", "1.0.0")["workflows"]
    names = {f"`{workflow['workflowId']}`" for workflow in workflows}
    assert {name for name in names if name not in README} == set()


def test_links_lead_to_existing_files_and_titles() -> None:
    def anchors(text: str) -> set[str]:
        titles = re.findall(r"(?m)^#+ (.+)$", text)
        return {
            re.sub(r"[^\w\- ]", "", title).strip().lower().replace(" ", "-")
            for title in titles
        }

    for target in re.findall(r"\]\((?!https?:)([^)]+)\)", README):
        name, _, anchor = target.partition("#")
        path = ROOT / name if name else ROOT / "README.md"
        assert path.exists(), target
        assert not anchor or anchor in anchors(path.read_text("utf-8")), target
