"""Добавляет запись "company" в настройки Claude Code, Codex и Cursor."""

import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import tomlkit

ENTRY = "company"


def bridge_command() -> list[str]:
    # Полный путь к Python из окружения клиента, поэтому PATH настраивать не нужно.
    return [sys.executable, "-m", "company_mcp", "bridge"]


def backup(path: Path) -> None:
    if path.exists():
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        shutil.copy2(path, path.with_name(f"{path.name}.bak-{stamp}"))


def add_to_codex(path: Path) -> None:
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    doc = tomlkit.parse(text)  # tomlkit сохраняет комментарии и порядок
    if "mcp_servers" not in doc:
        doc["mcp_servers"] = tomlkit.table(is_super_table=True)
    command = bridge_command()
    entry = tomlkit.table()
    entry["command"] = command[0]
    entry["args"] = command[1:]
    entry["startup_timeout_sec"] = 60
    doc["mcp_servers"][ENTRY] = entry
    backup(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(tomlkit.dumps(doc), encoding="utf-8")


def add_to_cursor(path: Path) -> None:
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    data = json.loads(text) if text.strip() else {}
    command = bridge_command()
    data.setdefault("mcpServers", {})[ENTRY] = {
        "command": command[0],
        "args": command[1:],
    }
    backup(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def add_to_claude(executable: str) -> None:
    backup(Path.home() / ".claude.json")
    # Если записи ещё нет, remove завершится с ошибкой, это нормально.
    subprocess.run(
        [executable, "mcp", "remove", "--scope", "user", ENTRY], capture_output=True
    )
    subprocess.run(
        [executable, "mcp", "add", "--scope", "user", ENTRY, "--", *bridge_command()],
        check=True,
        capture_output=True,
    )


def connect_all() -> None:
    home = Path.home()
    found = []

    claude = shutil.which("claude")
    if claude:
        found.append(("Claude Code", lambda: add_to_claude(claude)))
    if shutil.which("codex") or (home / ".codex").is_dir():
        found.append(("Codex", lambda: add_to_codex(home / ".codex" / "config.toml")))
    if shutil.which("cursor") or (home / ".cursor").is_dir():
        found.append(("Cursor", lambda: add_to_cursor(home / ".cursor" / "mcp.json")))

    if not found:
        print("Агенты не найдены. Подключите вручную по docs/CONNECT.md")
    for title, connect in found:
        try:
            connect()
            print(f"  {title}: подключён")
        except Exception as error:  # один агент не должен мешать остальным
            print(f"  {title}: не удалось ({error}). См. docs/CONNECT.md")
