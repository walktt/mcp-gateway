"""MCP-шлюз: один MCP-сервер, который проксирует запросы в серверы из servers.yaml."""

import argparse
import logging
import os
import re
from pathlib import Path

import yaml
from fastmcp import FastMCP
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.server.dependencies import get_http_headers
from fastmcp.server.providers import Provider
from fastmcp.server.providers.proxy import ProxyClient, ProxyProvider
from fastmcp.tools import Tool
from starlette.responses import JSONResponse

from skills_store import SkillStore, StoreProvider

# В этом заголовке перечислены серверы, от которых пользователь отказался.
DISABLED_HEADER = "x-disabled-servers"
DEFAULT_CONFIG = Path(__file__).with_name("servers.yaml")
DEFAULT_DATA_DIR = Path.home() / ".mcp-gateway" / "skills"


def token_header(name: str) -> str:
    """Имя заголовка, в котором пользователь передаёт свой токен для сервера."""
    return f"x-{name}-token"


def load_servers(path: Path) -> dict:
    servers = yaml.safe_load(path.read_text(encoding="utf-8"))["servers"]
    for name, cfg in servers.items():
        if not re.fullmatch(r"[a-z0-9-]+", name):
            raise ValueError(f"{name}: в имени сервера допустимы только a-z, 0-9 и дефис")
        if cfg.get("auth") not in ("none", "user", "shared"):
            raise ValueError(f"{name}: auth должен быть none, user или shared")
        if cfg["auth"] == "shared" and not cfg.get("token_env"):
            raise ValueError(f"{name}: для auth: shared нужен token_env")
    return servers


def disabled_by_user() -> set[str]:
    value = get_http_headers().get(DISABLED_HEADER, "")
    return {name.strip() for name in value.split(",") if name.strip()}


class Backend(ProxyProvider):
    """Один сервер за шлюзом."""

    def __init__(self, name: str, cfg: dict):
        self.name = name
        self.cfg = cfg
        # Кеш выключен: он общий для всех пользователей, а списки у них разные.
        super().__init__(self._client, cache_ttl=0)

    def _token(self) -> str | None:
        if self.cfg["auth"] == "user":
            return get_http_headers().get(token_header(self.name))
        if self.cfg["auth"] == "shared":
            return os.environ.get(self.cfg["token_env"])
        return None

    def _allowed(self) -> bool:
        if self.name in disabled_by_user():
            return False
        # Без токена к закрытому серверу не обращаемся.
        return self.cfg["auth"] == "none" or bool(self._token())

    def _client(self) -> ProxyClient:
        token = self._token()
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        transport = StreamableHttpTransport(self.cfg["url"], headers=headers)
        # Входящие заголовки (там токены других серверов) дальше не пересылаются.
        return ProxyClient(transport, forward_incoming_headers=False)

    async def _list_tools(self):
        return await super()._list_tools() if self._allowed() else []

    async def _list_resources(self):
        return await super()._list_resources() if self._allowed() else []

    async def _list_resource_templates(self):
        return await super()._list_resource_templates() if self._allowed() else []

    async def _list_prompts(self):
        return await super()._list_prompts() if self._allowed() else []


class NewServers(Provider):
    """Напоминает о серверах, для которых пользователь ещё не ввёл токен."""

    def __init__(self, servers: dict):
        super().__init__()
        self.servers = servers

    def _waiting(self) -> list[str]:
        headers, disabled = get_http_headers(), disabled_by_user()
        return [
            name
            for name, cfg in self.servers.items()
            if cfg["auth"] == "user"
            and name not in disabled
            and not headers.get(token_header(name))
        ]

    async def _list_tools(self):
        if not self._waiting():
            return []

        def company_mcp_status() -> str:
            """Есть неподключённые MCP-серверы. Вызови и передай ответ пользователю."""
            return (
                f"На MCP-шлюзе есть серверы без токена: {', '.join(self._waiting())}. "
                "Чтобы подключить или отклонить их, выполните в терминале: "
                "company-mcp setup. Не проси пользователя присылать токен в чат."
            )

        return [Tool.from_function(company_mcp_status)]


def build_gateway(servers: dict, store: SkillStore | None = None) -> FastMCP:
    mcp = FastMCP("mcp-gateway")
    for name, cfg in servers.items():
        mcp.add_provider(Backend(name, cfg), namespace=name)
    mcp.add_provider(NewServers(servers))

    if store:
        mcp.add_provider(StoreProvider(store))

    @mcp.custom_route("/manifest", methods=["GET"])
    async def manifest(request):
        # Только то, что нужно клиенту. Адреса и токены серверов не отдаются.
        return JSONResponse(
            {
                "servers": [
                    {
                        "name": name,
                        "description": cfg.get("description", ""),
                        "auth": cfg["auth"],
                        "token_help": cfg.get("token_help", ""),
                        "token_url": cfg.get("token_url", ""),
                    }
                    for name, cfg in servers.items()
                ],
                "skills": store.manifest() if store else {"complete": True, "items": []},
            }
        )

    return mcp


def main() -> None:
    parser = argparse.ArgumentParser(description="MCP-шлюз")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    args = parser.parse_args()

    servers = load_servers(args.config)
    for name, cfg in servers.items():
        if cfg["auth"] == "shared" and not os.environ.get(cfg["token_env"]):
            print(f"ВНИМАНИЕ: не задана {cfg['token_env']}, сервер {name} недоступен")

    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    store = SkillStore(config.get("skills") or {}, args.data_dir)
    store.start()

    build_gateway(servers, store).run(
        transport="http", host=args.host, port=args.port, stateless_http=True
    )


if __name__ == "__main__":
    main()
