import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "google_mcp", Path(__file__).with_name("google-mcp.py")
)
assert spec and spec.loader
google_mcp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(google_mcp)


def client_file(tmp_path: Path, kind: str) -> Path:
    path = tmp_path / "client.json"
    path.write_text(json.dumps({kind: {"client_id": "id", "client_secret": "s"}}))
    return path


def test_keeps_other_servers_and_stored_tokens(tmp_path: Path) -> None:
    settings = tmp_path / "settings.json"
    old = {"other": {"x": 1}, "google-gmail": {"oauth": {"tokens": {"t": 1}}}}
    settings.write_text(json.dumps({"mcpServers": old}))

    args = [str(client_file(tmp_path, "installed")), "--settings", str(settings)]
    assert google_mcp.main(args) == 0

    servers = json.loads(settings.read_text())["mcpServers"]
    assert servers["other"] == {"x": 1}
    assert servers["google-gmail"]["oauth"] == {"tokens": {"t": 1}}
    assert servers["google-docs"]["oauthClient"]["clientId"] == "id"
    assert servers["google-docs"]["transport"]["url"].endswith("/mcp/v1self")
    assert settings.stat().st_mode & 0o777 == 0o600


def test_creates_private_directory(tmp_path: Path) -> None:
    settings = tmp_path / "new" / "settings.json"
    args = [str(client_file(tmp_path, "installed")), "--settings", str(settings)]

    assert google_mcp.main(args) == 0
    assert settings.parent.stat().st_mode & 0o777 == 0o700


@pytest.mark.parametrize("content", ["[]", "not json"])
def test_reports_unreadable_settings(tmp_path: Path, content: str) -> None:
    settings = tmp_path / "settings.json"
    settings.write_text(content)
    args = [str(client_file(tmp_path, "installed")), "--settings", str(settings)]

    assert google_mcp.main(args) == 1
    assert settings.read_text() == content


@pytest.mark.parametrize(
    "env, expected",
    [
        ({"CLINE_MCP_SETTINGS_PATH": "/a/s.json"}, "/a/s.json"),
        ({"CLINE_DATA_DIR": "/d"}, "/d/settings/cline_mcp_settings.json"),
        ({"CLINE_DIR": "/c"}, "/c/data/settings/cline_mcp_settings.json"),
    ],
)
def test_follows_cline_path_overrides(
    monkeypatch: pytest.MonkeyPatch, env: dict[str, str], expected: str
) -> None:
    for name in ("CLINE_MCP_SETTINGS_PATH", "CLINE_DATA_DIR", "CLINE_DIR"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)

    assert google_mcp.default_settings() == Path(expected)


@pytest.mark.parametrize("kind", ["web", "other"])
def test_rejects_non_desktop_client(tmp_path: Path, kind: str) -> None:
    settings = tmp_path / "settings.json"
    args = [str(client_file(tmp_path, kind)), "--settings", str(settings)]

    assert google_mcp.main(args) == 1
    assert not settings.exists()
