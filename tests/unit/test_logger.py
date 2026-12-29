import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from src.config.settings import LogLevel, LogSettings
from src.utils.logger import CONSOLE_HANDLER_NAME, FILE_HANDLER_NAME, setup_logger
from src.utils.request_context import request_id_context

NAMES = {CONSOLE_HANDLER_NAME, FILE_HANDLER_NAME}


def _handlers() -> list[logging.Handler]:
    return [item for item in logging.getLogger().handlers if item.get_name() in NAMES]


@pytest.fixture
def settings(tmp_path: Path) -> Iterator[LogSettings]:
    """Settings of a new file, without the handlers of the application."""
    root = logging.getLogger()
    previous = _handlers()
    for handler in previous:
        root.removeHandler(handler)
    yield LogSettings(directory=tmp_path / "logs", max_bytes=1024, backup_count=1)
    for handler in _handlers():
        root.removeHandler(handler)
        handler.close()
    for handler in previous:
        root.addHandler(handler)


def test_only_application_records_are_written_once(settings: LogSettings) -> None:
    root_level = logging.getLogger().level
    setup_logger("src.other", settings)
    logger = setup_logger("src.example", settings)
    token = request_id_context.set("abc-1")
    try:
        logger.info("application event")
        logging.getLogger("sqlalchemy").error("library event")
    finally:
        request_id_context.reset(token)

    lines = settings.path.read_text().splitlines()
    assert len(lines) == 1
    assert lines[0].endswith("| src.example | INFO | abc-1 | application event")
    assert len(_handlers()) == 2
    assert logging.getLogger().level == root_level


def test_the_level_comes_from_the_settings(settings: LogSettings) -> None:
    changes = {"level": LogLevel.ERROR}
    logger = setup_logger("src.example", settings.model_copy(update=changes))

    logger.warning("hidden")
    logger.error("shown")

    assert "hidden" not in settings.path.read_text()
    assert "shown" in settings.path.read_text()


def test_the_file_rotates_with_its_settings(settings: LogSettings) -> None:
    logger = setup_logger("src.example", settings)
    for _ in range(60):
        logger.info("x" * 60)

    assert sorted(path.name for path in settings.directory.iterdir()) == [
        "app.log",
        "app.log.1",
    ]


def test_every_module_uses_the_central_logger() -> None:
    source = Path(__file__).parents[2] / "src"
    direct = [
        path.name
        for path in source.rglob("*.py")
        if "getLogger(" in path.read_text() and path.name != "logger.py"
    ]

    assert direct == []
