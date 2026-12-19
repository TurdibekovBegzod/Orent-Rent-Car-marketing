"""The default client of this installation — data/client/client.json ({"name", "handle"}), written per install and
kept out of git. Tools use its name when a plan or note doesn't say whose it is."""

import json
from pathlib import Path

CLIENT_FILE = Path("/opt/data/client/client.json")


def default_client() -> str:
    try:
        return (json.loads(CLIENT_FILE.read_text(encoding="utf-8")).get("name") or "").strip() or "default"
    except (OSError, ValueError):
        return "default"
