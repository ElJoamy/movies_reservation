"""Application logging; modules use `setup_logger(__name__, get_log_settings())`."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from typing import TYPE_CHECKING

import coloredlogs

from src.utils.request_context import request_id_context

if TYPE_CHECKING:
    from src.config.settings import LogSettings

CONSOLE_HANDLER_NAME = "movies-reservation-console"
FILE_HANDLER_NAME = "movies-reservation-file"
_FORMAT = "%(asctime)s | %(name)s | %(levelname)s | %(request_id)s | %(message)s"
_APPLICATION_LOGGER_PREFIX = "src."
_APPLICATION_ENTRYPOINT_LOGGER = "__main__"


class RequestContextFilter(logging.Filter):
    """Adds the request ID to our records and drops those of other libraries."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not (
            record.name.startswith(_APPLICATION_LOGGER_PREFIX)
            or record.name == _APPLICATION_ENTRYPOINT_LOGGER
        ):
            return False
        record.request_id = request_id_context.get()
        return True


def _find_handler(root_logger: logging.Logger, name: str) -> logging.Handler | None:
    return next(
        (handler for handler in root_logger.handlers if handler.get_name() == name),
        None,
    )


def _add_handler(
    root_logger: logging.Logger,
    handler: logging.Handler,
    name: str,
    formatter: logging.Formatter,
) -> logging.Handler:
    handler.set_name(name)
    handler.setFormatter(formatter)
    handler.addFilter(RequestContextFilter())
    root_logger.addHandler(handler)
    return handler


def setup_logger(name: str, settings: LogSettings) -> logging.Logger:
    """Return the logger of a module; the first call also creates the handlers."""
    root_logger = logging.getLogger()
    level = settings.level.value

    console = _find_handler(root_logger, CONSOLE_HANDLER_NAME) or _add_handler(
        root_logger,
        logging.StreamHandler(),
        CONSOLE_HANDLER_NAME,
        coloredlogs.ColoredFormatter(_FORMAT),
    )
    console.setLevel(level)

    file = _find_handler(root_logger, FILE_HANDLER_NAME)
    if file is None:
        settings.directory.mkdir(parents=True, exist_ok=True)
        file = _add_handler(
            root_logger,
            RotatingFileHandler(
                settings.path,
                maxBytes=settings.max_bytes,
                backupCount=settings.backup_count,
                encoding="utf-8",
            ),
            FILE_HANDLER_NAME,
            logging.Formatter(_FORMAT),
        )
    file.setLevel(level)

    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.propagate = True
    return logger
