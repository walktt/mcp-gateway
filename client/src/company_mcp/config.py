"""Настройки пользователя (~/.company-mcp/config.yaml) и manifest шлюза."""

import os
from pathlib import Path

import httpx
import yaml


def config_path() -> Path:
    home = os.environ.get("COMPANY_MCP_HOME") or Path.home() / ".company-mcp"
    return Path(home) / "config.yaml"


def load() -> dict:
    path = config_path()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None
    data = data or {}
    data.setdefault("gateway_url", None)
    data["servers"] = data.get("servers") or {}
    return data


def save(data: dict) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Файл с токенами сразу создаётся доступным только владельцу.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        yaml.safe_dump(data, file, allow_unicode=True, sort_keys=False)


def normalize_url(url: str) -> str:
    """Принимает адрес с /mcp или без, с http:// или без."""
    url = url.strip().rstrip("/").removesuffix("/mcp")
    return url if "://" in url else f"http://{url}"


def _get_manifest(gateway_url: str) -> dict:
    response = httpx.get(f"{gateway_url}/manifest", timeout=10)
    response.raise_for_status()
    return response.json()


def fetch_manifest(gateway_url: str) -> list[dict]:
    return _get_manifest(gateway_url)["servers"]


def fetch_skills(gateway_url: str) -> dict | None:
    """None - шлюз старой версии, без skills."""
    return _get_manifest(gateway_url).get("skills")


def state(server: dict, entry: dict | None) -> str:
    """enabled - выбран; disabled - отказ; new - нужен токен или ответ пользователя."""
    if entry is None:
        return "new"
    if not entry.get("enabled"):
        return "disabled"
    if server["auth"] == "user" and not entry.get("token"):
        return "new"
    return "enabled"


def active_servers(manifest: list[dict], config: dict) -> list[str]:
    """Серверы, доступные пользователю. Новые без личного токена включаются сами."""
    result = []
    for server in manifest:
        status = state(server, config["servers"].get(server["name"]))
        if status == "enabled" or (status == "new" and server["auth"] != "user"):
            result.append(server["name"])
    return result


def headers_for(config: dict) -> dict[str, str]:
    """Заголовки для шлюза: отказы и токены включённых серверов."""
    headers = {}
    disabled = [n for n, e in config["servers"].items() if not e.get("enabled")]
    if disabled:
        headers["X-Disabled-Servers"] = ",".join(disabled)
    for name, entry in config["servers"].items():
        if entry.get("enabled") and entry.get("token"):
            headers[f"X-{name}-Token"] = entry["token"]
    return headers
