#!/usr/bin/env python3
"""Register Google's Workspace MCP servers in Cline's MCP settings.

Reads a Google OAuth "Desktop app" client file and writes one server entry
per product. Other servers, and tokens Cline already stored, are kept.
"""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

SERVERS = {
    f"google-{name}": f"https://{name}mcp.googleapis.com/mcp/v1self"
    for name in ("gmail", "drive", "calendar", "docs")
}


def default_settings() -> Path:
    """Resolve the file Cline reads, honouring its overrides in its order."""
    env = os.environ
    if override := env.get("CLINE_MCP_SETTINGS_PATH"):
        return Path(override)
    if data := env.get("CLINE_DATA_DIR"):
        base = Path(data)
    else:
        base = Path(env.get("CLINE_DIR") or Path.home() / ".cline") / "data"
    return base / "settings/cline_mcp_settings.json"


def load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        raise ValueError(f"{path}: {err}") from err
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return data


def load_client(path: Path) -> dict[str, str]:
    data = load_json(path)
    try:
        # Only desktop clients accept Cline's unregistered loopback redirect.
        client = data["installed"]
        return {
            "clientId": client["client_id"],
            "clientSecret": client["client_secret"],
        }
    except (KeyError, TypeError) as err:
        raise ValueError(f"{path}: not a Desktop app OAuth client file") from err


def merge(settings: dict[str, Any], client: dict[str, str]) -> dict[str, Any]:
    servers = dict(settings.get("mcpServers") or {})
    for name, url in SERVERS.items():
        entry = dict(servers.get(name, {"disabled": False}))
        entry["transport"] = {"type": "streamableHttp", "url": url}
        entry["oauthClient"] = client
        servers[name] = entry
    return {**settings, "mcpServers": servers}


def write_private(path: Path, settings: dict[str, Any]) -> None:
    # Cline rewrites this file with umask permissions, so the directory is
    # what keeps the secret and tokens private.
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(settings, out, indent=2)
            out.write("\n")
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client_file", type=Path, help="client_secret.json")
    parser.add_argument("--settings", type=Path, default=default_settings())
    args = parser.parse_args(argv)
    try:
        client = load_client(args.client_file)
        current = load_json(args.settings) if args.settings.exists() else {}
        write_private(args.settings, merge(current, client))
    except (OSError, ValueError) as err:
        print(f"google-mcp: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
