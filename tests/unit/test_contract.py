"""OpenAPI and Arazzo stay complete and coherent."""

import inspect
import json
import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.routing import APIRoute
from jsonschema import Draft202012Validator
from pydantic import TypeAdapter

from src.app import create_app
from src.schemas.docs.arazzo import build_arazzo_document
from src.schemas.docs.openapi import build_openapi
from src.utils.errors import ApplicationError

# https://spec.openapis.org/arazzo/1.0/schema/2025-10-15
ARAZZO_SCHEMA = Path(__file__).parents[1] / "fixtures/arazzo-1.0-schema-2025-10-15.json"
API_DOCUMENT = Path(__file__).parents[2] / "docs/API.md"
STEP_REFERENCE = re.compile(r"\$steps\.(\w+)\.outputs\.(\w+)")
INPUT_REFERENCE = re.compile(r"\$inputs\.(\w+)")
WRITES = {"post", "put", "patch", "delete"}


@pytest.fixture(scope="module")
def openapi() -> dict[str, Any]:
    return build_openapi(create_app())


@pytest.fixture(scope="module")
def operations(openapi: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        operation["operationId"]: operation | {"method": method}
        for methods in openapi["paths"].values()
        for method, operation in methods.items()
    }


@pytest.fixture(scope="module")
def arazzo() -> dict[str, Any]:
    return build_arazzo_document("Movies", "1.0.0")


def _steps(arazzo: dict[str, Any]) -> list[dict[str, Any]]:
    return [step for flow in arazzo["workflows"] for step in flow["steps"]]


def test_operations_are_documented(
    openapi: dict[str, Any], operations: dict[str, dict[str, Any]]
) -> None:
    total = sum(len(methods) for methods in openapi["paths"].values())
    assert len(operations) == total
    tags = {tag["name"] for tag in openapi["tags"]}
    for name, operation in operations.items():
        assert re.fullmatch(r"[a-z][A-Za-z]+", name)
        assert operation["summary"] and operation["description"].strip(), name
        assert set(operation["tags"]) <= tags, name


def test_every_field_and_parameter_is_described(
    openapi: dict[str, Any], operations: dict[str, dict[str, Any]]
) -> None:
    missing = [
        f"{schema}.{field}"
        for schema, definition in openapi["components"]["schemas"].items()
        # FastAPI generates the multipart bodies.
        if not schema.startswith("Body_")
        for field, value in definition.get("properties", {}).items()
        if not value.get("description")
    ]
    missing += [
        f"{name}:{parameter['name']}"
        for name, operation in operations.items()
        for parameter in operation.get("parameters", [])
        if not parameter.get("description")
    ]
    assert missing == []


def test_request_bodies_have_examples(openapi: dict[str, Any]) -> None:
    missing = [
        f"{schema}.{field}"
        for schema, definition in openapi["components"]["schemas"].items()
        if schema.endswith("Request")
        for field, value in definition["properties"].items()
        if not value.get("examples")
    ]
    assert missing == []


def _validator(openapi: dict[str, Any], schema: dict[str, Any]) -> Any:
    return Draft202012Validator(schema | {"components": openapi["components"]})


def test_every_json_body_has_valid_examples(
    openapi: dict[str, Any], operations: dict[str, dict[str, Any]]
) -> None:
    for name, operation in operations.items():
        bodies = {"request": operation.get("requestBody", {}), **operation["responses"]}
        for status, body in bodies.items():
            content = body.get("content", {}).get("application/json")
            if content is None:
                continue
            assert content.get("examples"), (name, status)
            validator = _validator(openapi, content["schema"])
            for label, example in content["examples"].items():
                errors = list(validator.iter_errors(example["value"]))
                assert errors == [], (name, status, label)


def _routes(items: Iterable[Any]) -> Iterator[APIRoute]:
    for item in items:
        if isinstance(item, APIRoute):
            yield item
        elif router := getattr(item, "original_router", None):
            yield from _routes(router.routes)


def test_response_examples_are_complete_and_say_the_real_message(
    operations: dict[str, dict[str, Any]],
) -> None:
    routes = {route.operation_id: route for route in _routes(create_app().routes)}
    for name, operation in operations.items():
        source = inspect.getsource(routes[name].endpoint)
        for status, response in operation["responses"].items():
            content = response.get("content", {}).get("application/json")
            if content is None or not status.startswith("2"):
                continue
            for example in content["examples"].values():
                value = example["value"]
                model = TypeAdapter(routes[name].response_model).validate_python(value)
                # Equal after a round trip: no missing, extra or badly written field.
                assert model.model_dump(mode="json", by_alias=True) == value, name
                assert "message" not in value or f'"{value["message"]}"' in source, name


def test_queries_and_optional_bodies_show_several_situations(
    openapi: dict[str, Any], operations: dict[str, dict[str, Any]]
) -> None:
    for name, operation in operations.items():
        content = operation["responses"].get("200", {}).get("content", {})
        if (
            operation["method"] == "get"
            and "application/json" in content
            and name not in {"getHealth", "getReadiness"}
        ):
            assert len(content["application/json"]["examples"]) > 1, name
        body = operation.get("requestBody", {}).get("content", {})
        if "application/json" in body:
            reference = body["application/json"]["schema"]["$ref"].rpartition("/")[2]
            schema = openapi["components"]["schemas"][reference]
            if set(schema["properties"]) - set(schema.get("required", [])):
                assert len(body["application/json"]["examples"]) > 1, name


def test_session_writes_declare_csrf(operations: dict[str, dict[str, Any]]) -> None:
    for name, operation in operations.items():
        for requirement in operation.get("security", []):
            assert ("csrfToken" in requirement) == (operation["method"] in WRITES), name


def test_references_resolve(openapi: dict[str, Any]) -> None:
    text = json.dumps(openapi)
    used = set(re.findall(r"#/components/schemas/([^\"]+)", text))

    assert used <= set(openapi["components"]["schemas"])
    assert "HTTPValidationError" not in text


def test_api_document_lists_every_endpoint_and_error(openapi: dict[str, Any]) -> None:
    text = API_DOCUMENT.read_text()
    expected = {
        f"`{method.upper()} {path.removeprefix('/api/v1')}`"
        for path, methods in openapi["paths"].items()
        for method in methods
    } | {f"`{error.error_code}`" for error in ApplicationError.__subclasses__()}

    assert {item for item in expected if item not in text} == set()


def test_arazzo_follows_the_official_schema(arazzo: dict[str, Any]) -> None:
    schema = json.loads(ARAZZO_SCHEMA.read_text())

    assert list(Draft202012Validator(schema).iter_errors(arazzo)) == []


def test_every_operation_takes_part_in_a_situation(
    arazzo: dict[str, Any], operations: dict[str, dict[str, Any]]
) -> None:
    used = {step["operationId"] for step in _steps(arazzo)}

    assert set(operations) - used == {"getHealth", "getReadiness"}
    for flow in arazzo["workflows"]:
        assert flow["summary"].startswith("How to "), flow["workflowId"]
        assert len(flow["steps"]) > 1, flow["workflowId"]


def test_arazzo_steps_match_the_operations(
    arazzo: dict[str, Any],
    openapi: dict[str, Any],
    operations: dict[str, dict[str, Any]],
) -> None:
    for step in _steps(arazzo):
        operation = operations[step["operationId"]]
        parameters = operation.get("parameters", [])
        declared = {(item["name"], item["in"]) for item in parameters}
        required = {(p["name"], p["in"]) for p in parameters if p.get("required")}
        used = {(item["name"], item["in"]) for item in step.get("parameters", [])}
        assert required <= used <= declared, step["stepId"]

        status = step["successCriteria"][0]["condition"].rpartition(" ")[2]
        assert status in operation["responses"], step["stepId"]

        payload = set(step.get("requestBody", {}).get("payload", {}))
        if "requestBody" in operation:
            kind = step["requestBody"]["contentType"]
            content = operation["requestBody"]["content"][kind]
            name = content["schema"]["$ref"].rpartition("/")[2]
            body = openapi["components"]["schemas"][name]
            assert set(body.get("required", [])) <= payload, step["stepId"]
            assert payload <= set(body["properties"]), step["stepId"]
        else:
            assert not payload, step["stepId"]


def test_arazzo_outputs_exist_in_the_responses(
    arazzo: dict[str, Any],
    openapi: dict[str, Any],
    operations: dict[str, dict[str, Any]],
) -> None:
    def resolve(schema: dict[str, Any]) -> dict[str, Any]:
        while "$ref" in schema:
            name = schema["$ref"].rpartition("/")[2]
            schema = openapi["components"]["schemas"][name]
        return schema

    for step in _steps(arazzo):
        responses = operations[step["operationId"]]["responses"]
        status = step["successCriteria"][0]["condition"].rpartition(" ")[2]
        for output in step.get("outputs", {}).values():
            schema = responses[status]["content"]["application/json"]["schema"]
            for part in output.partition("#/")[2].split("/"):
                schema = resolve(schema)
                schema = (
                    schema["items"] if part.isdigit() else schema["properties"][part]
                )


def test_arazzo_references_are_declared(arazzo: dict[str, Any]) -> None:
    for flow in arazzo["workflows"]:
        text = json.dumps(flow)
        assert set(INPUT_REFERENCE.findall(text)) == set(flow["inputs"]["properties"])
        seen: dict[str, set[str]] = {}
        for step in flow["steps"]:
            for step_id, output in STEP_REFERENCE.findall(json.dumps(step)):
                assert output in seen[step_id], flow["workflowId"]
            seen[step["stepId"]] = set(step.get("outputs", {}))
        for step_id, output in STEP_REFERENCE.findall(json.dumps(flow["outputs"])):
            assert output in seen[step_id], flow["workflowId"]
