"""Profile .env lookup shared by every module."""

import os
from pathlib import Path

TEAM_ENV = Path(os.environ.get("MARKETOLOG_TEAM_ENV", "/opt/data/.env"))


def env(key: str) -> str:
    """Profile .env value (Hermes loads it), falling back to the process environment."""
    try:
        from hermes_cli.config import get_env_value
        value = get_env_value(key)
        if value:
            return value
    except Exception:
        pass
    return os.environ.get(key, "")


def team_env(key: str) -> str:
    """The profile's value, else the team's main data/.env — for keys kept only there (apply-env.sh does not copy
    INSTAGRAM_* and META_* into the workers' .env)."""
    value = env(key)
    if value:
        return value
    try:
        for line in TEAM_ENV.read_text(encoding="utf-8").splitlines():
            k, sep, v = line.partition("=")
            if sep and k.strip().removeprefix("export ").strip() == key:
                return v.strip().strip("'\"")
    except OSError:
        pass
    return ""
