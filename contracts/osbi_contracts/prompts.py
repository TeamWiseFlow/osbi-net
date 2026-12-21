"""Validated local prompt overrides shared by client and server runtimes."""
from functools import lru_cache
import json
from pathlib import Path
import re


@lru_cache(maxsize=8)
def _read_prompts(path, modified_ns, size, allowed):
    try:
        values = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        raise ValueError(f"Cannot read prompt overrides: {path}") from error
    if not isinstance(values, dict):
        raise ValueError("Prompt overrides must be a JSON object")
    unknown = set(values) - set(allowed)
    if unknown:
        raise ValueError(f"Unknown prompt override keys: {sorted(unknown)}")
    if any(not isinstance(value, str) or not value.strip() for value in values.values()):
        raise ValueError("Prompt overrides must contain nonempty strings")
    return values


def load_prompt_overrides(path, allowed):
    """Read an explicit UTF-8 JSON file; an unset path keeps built-in defaults."""
    if not path or not str(path).strip():
        return {}
    file = Path(path).expanduser().resolve()
    try:
        stat = file.stat()
    except OSError as error:
        raise ValueError(f"Cannot read prompt overrides: {file}") from error
    return dict(_read_prompts(str(file), stat.st_mtime_ns, stat.st_size, tuple(sorted(allowed))))


def render_prompt(template, **values):
    """Replace documented placeholders while preserving JSON and other braces."""
    return re.sub(r"\{([a-z_]+)\}",
                  lambda match: str(values.get(match[1], match[0])), template)
