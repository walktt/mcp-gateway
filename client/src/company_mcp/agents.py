"""Записывает шлюз в настройки Claude Code, Codex и Cursor (запись "company")."""

import json
import os
import shutil
from datetime import datetime
from pathlib import Path

import tomlkit

ENTRY = "company"


def save(path: Path, text: str) -> None:
    """Пишет файл, только если он изменился. Старая версия сохраняется рядом."""
    if path.exists():
        if path.read_text(encoding="utf-8-sig") == text:
            return
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        shutil.copy2(path, path.with_name(f"{path.name}.bak-{stamp}"))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp")
    # В файле токены, поэтому доступ только владельцу.
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        file.write(text)
    os.replace(tmp, path)


def add_to_codex(path: Path, url: str, headers: dict) -> None:
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    doc = tomlkit.parse(text)  # tomlkit сохраняет комментарии и порядок
    if "mcp_servers" not in doc:
        doc["mcp_servers"] = tomlkit.table(is_super_table=True)
    entry = tomlkit.table()
    entry["url"] = url
    if headers:
        table = tomlkit.inline_table()
        table.update(headers)
        entry["http_headers"] = table
    doc["mcp_servers"][ENTRY] = entry
    save(path, tomlkit.dumps(doc))


def add_to_json(path: Path, entry: dict) -> None:
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    data = json.loads(text) if text.strip() else {}
    data.setdefault("mcpServers", {})[ENTRY] = entry
    save(path, json.dumps(data, indent=2, ensure_ascii=False))


def add_to_cursor(path: Path, url: str, headers: dict) -> None:
    add_to_json(path, {"url": url, "headers": headers})


def add_to_claude(path: Path, url: str, headers: dict) -> None:
    add_to_json(path, {"type": "http", "url": url, "headers": headers})


def claude_config() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home()) / ".claude.json"


def connect_all(url: str, headers: dict) -> None:
    home = Path.home()
    found = []
    if shutil.which("claude") or claude_config().is_file():
        found.append(("Claude Code", add_to_claude, claude_config()))
    if shutil.which("codex") or (home / ".codex").is_dir():
        found.append(("Codex", add_to_codex, home / ".codex" / "config.toml"))
    if shutil.which("cursor") or (home / ".cursor").is_dir():
        found.append(("Cursor", add_to_cursor, home / ".cursor" / "mcp.json"))

    if not found:
        print("Агенты не найдены. Подключите вручную по docs/CONNECT.md")
    for title, add, path in found:
        try:
            add(path, url, headers)
            print(f"  {title}: настроен ({path})")
        except Exception as error:  # один агент не должен мешать остальным
            # Текст ошибки не печатаем: в нём может оказаться содержимое файла с токенами.
            print(f"  {title}: не удалось ({type(error).__name__}). См. docs/CONNECT.md")
