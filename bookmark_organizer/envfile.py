"""Load a local .env file without extra dependencies.

Existing environment variables win, so a shell export is never overwritten.
Blank values and comments are ignored. A leading ``export `` is allowed.
"""

import os
from pathlib import Path

from bookmark_organizer.errors import AppError


def load_dotenv(path: str | Path = ".env") -> None:
    file_path = Path(path)
    if not file_path.is_file():
        return
    try:
        text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise AppError(f"Could not read {file_path}: {exc}") from exc
    for key, value in parse_dotenv(text).items():
        os.environ.setdefault(key, value)


def parse_dotenv(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        if key and value:
            values[key] = value
    return values
