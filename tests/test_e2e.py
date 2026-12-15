"""Сквозные тесты: локальные тестовые серверы -> шлюз -> клиент. Интернет не нужен."""

import asyncio
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

import pytest
import tomlkit
import uvicorn
from fastmcp import Client, FastMCP
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.server.dependencies import get_http_headers

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "gateway"), str(ROOT / "client" / "src")]

from company_mcp import agents, cli  # noqa: E402
from company_mcp import config as cfg  # noqa: E402
from gateway import build_gateway  # noqa: E402


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def serve(mcp: FastMCP) -> str:
    port = free_port()
    app = mcp.http_app(stateless_http=True)
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.02)
    return f"http://127.0.0.1:{port}"


def echo_server() -> str:
    """Возвращает заголовки, которые до него дошли."""
    mcp = FastMCP("echo")

    @mcp.tool
    def headers() -> dict:
        received = get_http_headers(include_all=True)
        return {
            k: v
            for k, v in received.items()
            if k == "authorization" or k.startswith("x-")
        }

    return serve(mcp) + "/mcp"


@pytest.fixture(scope="module")
def gateway_url():
    os.environ["TEST_SHARED_TOKEN"] = "shared-secret"
    servers = {
        "alpha": {
            "url": echo_server(),
            "auth": "user",
            "token_url": "https://tokens.local/alpha",
        },
        "beta": {
            "url": echo_server(),
            "auth": "user",
            "token_url": "https://tokens.local/beta",
        },
        "open": {"url": echo_server(), "auth": "none"},
        "team": {"url": echo_server(), "auth": "shared", "token_env": "TEST_SHARED_TOKEN"},
        "down": {"url": "http://127.0.0.1:9/mcp", "auth": "none"},
    }
    return serve(build_gateway(servers))


def run(client_transport, *calls):
    async def inner():
        async with Client(client_transport) as client:
            names = {t.name for t in await client.list_tools()}
            results = [(await client.call_tool(c, {})).data for c in calls]
            return names, results

    return asyncio.run(inner())


def direct(url, headers):
    return StreamableHttpTransport(f"{url}/mcp", headers=headers)


def test_each_server_gets_only_its_token(gateway_url):
    headers = {"X-alpha-Token": "a-1", "X-beta-Token": "b-1", "Authorization": "Bearer gw"}
    _, (alpha, beta, open_, team) = run(
        direct(gateway_url, headers),
        "alpha_headers", "beta_headers", "open_headers", "team_headers",
    )
    assert alpha == {"authorization": "Bearer a-1"}
    assert beta == {"authorization": "Bearer b-1"}
    assert open_ == {}
    assert team == {"authorization": "Bearer shared-secret"}


def test_two_users_do_not_mix(gateway_url):
    async def user(token):
        async with Client(direct(gateway_url, {"X-alpha-Token": token})) as client:
            return [(await client.call_tool("alpha_headers", {})).data for _ in range(5)]

    async def both():
        return await asyncio.gather(user("ivan"), user("maria"))

    ivan, maria = asyncio.run(both())
    assert {r["authorization"] for r in ivan} == {"Bearer ivan"}
    assert {r["authorization"] for r in maria} == {"Bearer maria"}


def test_no_token_means_no_tools(gateway_url):
    run(direct(gateway_url, {"X-alpha-Token": "a"}))  # до этого у alpha был доступ
    names, _ = run(direct(gateway_url, {}))
    assert names == {"open_headers", "team_headers", "company_mcp_status"}


def test_disabled_server_cannot_be_called(gateway_url):
    transport = direct(gateway_url, {"X-Disabled-Servers": "alpha", "X-alpha-Token": "a"})
    with pytest.raises(Exception):
        run(transport, "alpha_headers")


def save_config(home, url, servers, monkeypatch):
    monkeypatch.setenv("COMPANY_MCP_HOME", str(home))
    cfg.save({"gateway_url": url, "servers": servers})


def test_status_tool_reports_only_new_servers(gateway_url):
    headers = cfg.headers_for({"servers": {"alpha": {"enabled": True, "token": "a-9"}}})
    names, (status,) = run(direct(gateway_url, headers), "company_mcp_status")
    assert "beta" in status and "alpha" not in status
    assert names == {"alpha_headers", "open_headers", "team_headers", "company_mcp_status"}


def test_declined_servers_are_hidden_and_not_reported(gateway_url):
    servers = {"alpha": {"enabled": False, "token": "old"}, "beta": {"enabled": False}}
    headers = cfg.headers_for({"servers": servers})
    assert "X-alpha-Token" not in headers  # токен отключённого сервера не уходит
    names, _ = run(direct(gateway_url, headers))
    assert names == {"open_headers", "team_headers"}


def test_setup_asks_only_new_servers(gateway_url, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("COMPANY_MCP_HOME", str(tmp_path))
    written = []
    monkeypatch.setattr(agents, "connect_all", lambda url, headers: written.append((url, headers)))
    monkeypatch.setattr(cli, "getpass", lambda prompt: "tok" if "alpha" in prompt else "")
    opened = []
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)

    def answer(prompt):
        if "Адрес" in prompt:
            return gateway_url
        return "y" if "alpha" in prompt else ""  # на beta просто Enter

    monkeypatch.setattr("builtins.input", answer)
    monkeypatch.setattr(sys, "argv", ["company-mcp", "setup"])
    cli.main()
    servers = cfg.load()["servers"]
    assert servers["alpha"] == {"enabled": True, "token": "tok"}
    assert servers["beta"] == {"enabled": False}
    assert servers["open"] == {"enabled": True}
    assert opened == ["https://tokens.local/alpha"]  # для beta браузер не открывался
    out = capsys.readouterr().out
    assert "alpha: ok" in out and "beta: отключён" in out and "down: ОШИБКА" in out

    def fail(prompt):
        raise AssertionError(prompt)

    monkeypatch.setattr(cli, "getpass", fail)
    cli.main()  # повторный запуск ничего не спрашивает
    url, headers = written[-1]
    assert url == f"{gateway_url}/mcp"
    assert headers == {"X-Disabled-Servers": "beta", "X-alpha-Token": "tok"}


@pytest.mark.parametrize("command", [["enable", "beta"], ["setup", "--reset-token", "beta"]])
def test_explicit_token_request_opens_page_at_once(gateway_url, tmp_path, monkeypatch, command):
    servers = {name: {"enabled": False} for name in ("alpha", "beta", "open", "team", "down")}
    save_config(tmp_path, gateway_url, servers, monkeypatch)
    monkeypatch.setattr(agents, "connect_all", lambda url, headers: None)
    opened = []
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    monkeypatch.setattr(cli, "getpass", lambda prompt: "new-token")

    def answer(prompt):
        assert "Адрес" in prompt, prompt  # вопроса [y/N] быть не должно
        return gateway_url

    monkeypatch.setattr("builtins.input", answer)
    monkeypatch.setattr(sys, "argv", ["company-mcp", *command])
    cli.main()
    assert opened == ["https://tokens.local/beta"]
    assert cfg.load()["servers"]["beta"] == {"enabled": True, "token": "new-token"}


@pytest.mark.parametrize("url", ["", "file:///etc/passwd", "calc.exe", "http://x/\x1b[2J"])
def test_only_web_pages_are_opened(url, monkeypatch):
    opened = []
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    cli.open_token_page(url)
    assert opened == []


def test_agent_configs_are_only_extended(tmp_path):
    codex = tmp_path / "config.toml"
    codex.write_text(
        '# мой комментарий\nmodel = "x"\n\n[mcp_servers.other]\ncommand = "other"\n'
        '\n[mcp_servers.company]\ncommand = "python"\nargs = ["bridge"]\n',
        encoding="utf-8",
    )
    cursor = tmp_path / "mcp.json"
    cursor.write_text('{"mcpServers": {"other": {"url": "http://x"}}}', encoding="utf-8")
    claude = tmp_path / ".claude.json"
    claude.write_text('{"theme": "dark"}', encoding="utf-8")
    url, headers = "http://gw/mcp", {"X-omd-Token": 'a&b"c'}

    for _ in range(2):  # повторный запуск не плодит записи и копии
        agents.add_to_codex(codex, url, headers)
        agents.add_to_cursor(cursor, url, headers)
        agents.add_to_claude(claude, url, headers)

    text = codex.read_text(encoding="utf-8")
    doc = tomlkit.parse(text)
    assert "# мой комментарий" in text and doc["model"] == "x"
    assert set(doc["mcp_servers"]) == {"other", "company"}
    assert doc["mcp_servers"]["company"].unwrap() == {"url": url, "http_headers": headers}
    servers = json.loads(cursor.read_text())["mcpServers"]
    assert servers["company"] == {"url": url, "headers": headers} and "other" in servers
    data = json.loads(claude.read_text())
    assert data["theme"] == "dark"
    assert data["mcpServers"]["company"] == {"type": "http", "url": url, "headers": headers}
    for name in ("config.toml", "mcp.json", ".claude.json"):
        assert len(list(tmp_path.glob(f"{name}.bak-*"))) == 1


def test_broken_cursor_config_is_left_alone(tmp_path):
    cursor = tmp_path / "mcp.json"
    cursor.write_text("{ // comment\n}", encoding="utf-8")
    with pytest.raises(ValueError):
        agents.add_to_cursor(cursor, "http://gw/mcp", {})
    assert cursor.read_text() == "{ // comment\n}"
