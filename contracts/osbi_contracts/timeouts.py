"""Shared timeout defaults and validated operator overrides."""
import math
import os

DEFAULT_TIMEOUT_SECONDS = 300
MODEL_TIMEOUT_ENV = "OSBI_MODEL_TIMEOUT_SECONDS"


def resolve_timeout_seconds(configured, *environment_names):
    """Use the first nonblank environment override, then the configured value."""
    value, label = configured, "Timeout"
    for name in environment_names:
        override = os.environ.get(name, "").strip()
        if override:
            value, label = override, name
            break
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a positive finite number of seconds") from None
    if isinstance(value, bool) or not math.isfinite(seconds) or seconds <= 0:
        raise ValueError(f"{label} must be a positive finite number of seconds")
    return seconds
