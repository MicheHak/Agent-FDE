"""Logs JSON sur stdout, une ligne par événement."""

import json
import logging
import sys
from datetime import UTC, datetime

from app import config

# Attributs natifs d'un LogRecord : tout le reste vient de `extra`.
_STANDARD = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        line.update({k: v for k, v in vars(record).items() if k not in _STANDARD})
        if record.exc_info:
            line["trace"] = self.formatException(record.exc_info)
        return json.dumps(line, ensure_ascii=False, default=str)


def setup_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    level = logging.getLevelNamesMapping().get(config.LOG_LEVEL.upper(), logging.INFO)
    root.setLevel(level)
    for name in config.invalid_vars:
        log(logging.getLogger(__name__), "config.invalid_int", level=logging.WARNING, variable=name)


def log(
    logger: logging.Logger,
    msg: str,
    *,
    level: int = logging.INFO,
    exc_info: bool = False,
    **champs: object,
) -> None:
    logger.log(level, msg, exc_info=exc_info, extra=champs)
