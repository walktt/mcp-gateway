"""Команды company-mcp."""

import argparse
import asyncio
import webbrowser
from getpass import getpass

import httpx
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport

from company_mcp import agents, skills_sync
from company_mcp import config as cfg


def manifest_or_exit(url: str) -> list[dict]:
    try:
        return cfg.fetch_manifest(url)
    except (httpx.HTTPError, ValueError, KeyError) as error:
        raise SystemExit(f"Шлюз {url} недоступен: {error}")


def open_token_page(url: str) -> None:
    """Открывает страницу получения токена. Только веб-адреса: ссылка приходит от шлюза."""
    if not url:
        return
    if not url.startswith(("http://", "https://")) or not url.isprintable():
        print(f"  Ссылка не открыта, нужен адрес http или https: {url!r}")
        return
    print(f"  Открываю страницу: {url}")
    webbrowser.open(url)


def ask_token(server: dict) -> dict:
    """Ждёт токен. Пустой ввод означает отказ."""
    if server["token_help"]:
        print(f"  Подсказка: {server['token_help']}")
    open_token_page(server.get("token_url", ""))
    token = getpass(f"  {server['name']}: токен (ввод скрыт, Enter - не подключать): ").strip()
    return {"enabled": True, "token": token} if token else {"enabled": False}


def ask_server(server: dict) -> dict:
    """Спрашивает пользователя про новый сервер."""
    title = f"{server['name']} ({server['description']})"
    if server["auth"] == "user":
        answer = input(f"  {title}: ввести токен? [y/N]: ").strip().lower()
        if answer not in ("y", "yes", "д", "да"):
            return {"enabled": False}
        return ask_token(server)
    answer = input(f"  {title}: подключить? [Y/n]: ").strip().lower()
    return {"enabled": answer not in ("n", "no", "н", "нет")}


def connect_agents(config: dict) -> None:
    print("Настраиваю агентов:")
    agents.connect_all(f"{config['gateway_url']}/mcp", cfg.headers_for(config))


def setup(args) -> None:
    config = cfg.load()
    current = config["gateway_url"] or "http://127.0.0.1:8000"
    url = cfg.normalize_url(input(f"Адрес MCP-шлюза [{current}]: ") or current)
    manifest = manifest_or_exit(url)

    # Токены выданы для конкретного шлюза: на другой адрес их не отправляем.
    if config["gateway_url"] and config["gateway_url"] != url:
        print("Адрес шлюза изменился, токены нужно ввести заново.")
        config["servers"] = {}
    config["gateway_url"] = url
    print(f"Серверы на шлюзе: {', '.join(s['name'] for s in manifest)}")

    if args.reset_token:
        server = next((s for s in manifest if s["name"] == args.reset_token), None)
        if not server or server["auth"] != "user":
            raise SystemExit(f"{args.reset_token}: такого сервера с личным токеном нет")
        config["servers"][server["name"]] = ask_token(server)

    for server in manifest:
        if cfg.state(server, config["servers"].get(server["name"])) == "new":
            config["servers"][server["name"]] = ask_server(server)
    cfg.save(config)

    connect_agents(config)
    sync(args)
    print("Проверка:")
    check(args)
    print("Готово. Перезапустите агентов.")


async def count_tools(config: dict, name: str, others: list[str]) -> int:
    headers = cfg.headers_for(config)
    headers["X-Disabled-Servers"] = ",".join(others)  # проверяем только один сервер
    transport = StreamableHttpTransport(f"{config['gateway_url']}/mcp", headers=headers)
    async with Client(transport, timeout=30) as client:
        tools = await client.list_tools()
    return sum(tool.name.startswith(f"{name}_") for tool in tools)


def check(args) -> None:
    config = cfg.load()
    if not config["gateway_url"]:
        raise SystemExit("Сначала выполните: company-mcp setup")
    manifest = manifest_or_exit(config["gateway_url"])
    active = cfg.active_servers(manifest, config)
    for server in manifest:
        name = server["name"]
        if name not in active:
            status = cfg.state(server, config["servers"].get(name))
            text = "отключён" if status == "disabled" else "новый, нужен токен (setup)"
        else:
            try:
                others = [s["name"] for s in manifest if s["name"] != name]
                count = asyncio.run(count_tools(config, name, others))
                text = (
                    f"ok, инструментов: {count}"
                    if count
                    else "ОШИБКА: нет инструментов (проверьте токен и доступность сервера)"
                )
            except Exception as error:
                text = f"ОШИБКА: {error}"
        print(f"  {name}: {text}")
    print("Skills:")
    for line in skills_sync.status(config):
        print(f"  {line}")


def sync(args) -> None:
    config = cfg.load()
    if not config["gateway_url"]:
        raise SystemExit("Сначала выполните: company-mcp setup")
    print("Skills:")
    try:
        messages = skills_sync.sync(config)
    except Exception as error:
        messages = [f"ОШИБКА: {error}"]
    for message in messages or ["изменений нет"]:
        print(f"  {message}")


def set_enabled(name: str, enabled: bool) -> None:
    config = cfg.load()
    if not config["gateway_url"]:
        raise SystemExit("Сначала выполните: company-mcp setup")
    manifest = manifest_or_exit(config["gateway_url"])
    server = next((s for s in manifest if s["name"] == name), None)
    if not server:
        raise SystemExit(f"{name}: на шлюзе нет такого сервера")

    entry = config["servers"].get(name) or {}
    entry["enabled"] = enabled
    if enabled and server["auth"] == "user" and not entry.get("token"):
        entry = ask_token(server)
    config["servers"][name] = entry
    cfg.save(config)
    connect_agents(config)
    state = "включён" if entry["enabled"] else "отключён"
    print(f"{name}: {state}. Перезапустите агентов.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="company-mcp", description="Клиент MCP-шлюза")
    commands = parser.add_subparsers(dest="command", required=True)

    setup_parser = commands.add_parser("setup", help="настроить шлюз, токены и агентов")
    setup_parser.add_argument("--reset-token", metavar="СЕРВЕР")
    commands.add_parser("check", help="показать состояние серверов")
    for command, text in (("enable", "включить"), ("disable", "отключить")):
        sub = commands.add_parser(command, help=f"{text} сервер")
        sub.add_argument("server")
    commands.add_parser("sync", help="обновить skills")

    args = parser.parse_args()
    if args.command == "setup":
        setup(args)
    elif args.command == "check":
        check(args)
    elif args.command == "sync":
        sync(args)
    else:
        set_enabled(args.server, args.command == "enable")
