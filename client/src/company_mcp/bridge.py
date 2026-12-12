"""Локальный MCP-сервер (stdio), который пересылает запросы агента на шлюз."""

from fastmcp import FastMCP
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.server.providers.proxy import FastMCPProxy, ProxyClient

from company_mcp import config as cfg
from company_mcp import skills_sync


def build_bridge() -> FastMCP:
    config = cfg.load()
    if not config["gateway_url"]:
        raise SystemExit("company-mcp не настроен. Выполните: company-mcp setup")

    problem = ""
    try:
        manifest = cfg.fetch_manifest(config["gateway_url"])
        names = cfg.active_servers(manifest, config)
        waiting = [
            s["name"]
            for s in manifest
            if s["auth"] == "user"
            and cfg.state(s, config["servers"].get(s["name"])) == "new"
        ]
        if waiting:
            problem = (
                f"На MCP-шлюзе есть серверы без токена: {', '.join(waiting)}. "
                "Чтобы подключить или отклонить их, выполните в терминале: company-mcp setup. "
                "Не проси пользователя присылать токен в чат."
            )
    except Exception as error:  # агент должен запуститься и без шлюза
        names = [n for n, e in config["servers"].items() if e.get("enabled")]
        problem = (
            f"MCP-шлюз {config['gateway_url']} недоступен ({type(error).__name__}). "
            "Проверьте, что он запущен, и перезапустите агента."
        )

    headers = cfg.headers_for(names, config)

    def client_factory() -> ProxyClient:
        transport = StreamableHttpTransport(
            f"{config['gateway_url']}/mcp", headers=headers
        )
        # mode="auto": в старом режиме протокола skills не пересылаются.
        return ProxyClient(transport, forward_incoming_headers=False, mode="auto")

    bridge = FastMCPProxy(
        client_factory=client_factory,
        name="company",
        instructions=problem or None,
        skills=True,
    )

    if problem:

        @bridge.tool
        def company_mcp_status() -> str:
            """Сообщает о новых или недоступных MCP-серверах. Вызови и передай ответ пользователю."""
            return problem

    return bridge


def run() -> None:
    # stdout занят протоколом MCP, поэтому без баннера.
    bridge = build_bridge()
    skills_sync.start_background()
    bridge.run(show_banner=False)
