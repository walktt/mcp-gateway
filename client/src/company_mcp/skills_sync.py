"""Копирует skills со шлюза в папки агентов и держит их актуальными."""

import asyncio
import hashlib
import json
import os
import re
import shutil
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport

from company_mcp import config as cfg

NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
INTERVAL = 300


def skill_hash(skill) -> str:
    """Так же считает шлюз (gateway/skills_store.py)."""
    digest = hashlib.sha256()
    for path in sorted(skill.files):
        digest.update(path.encode() + b"\0" + hashlib.sha256(skill.files[path]).digest())
    return digest.hexdigest()


def targets(config: dict) -> list[Path]:
    """Папки из config.yaml (skills_targets) или по найденным агентам."""
    if config.get("skills_targets") is not None:
        return [Path(p).expanduser() for p in config["skills_targets"]]
    home = Path.home()
    result = []
    # Codex читает ~/.agents/skills. Cursor тоже, поэтому отдельная копия ему не нужна.
    if any(shutil.which(a) or (home / f".{a}").is_dir() for a in ("codex", "cursor")):
        result.append(home / ".agents" / "skills")
    if shutil.which("claude") or (home / ".claude").is_dir():
        result.append(home / ".claude" / "skills")
    return result


def state_path() -> Path:
    return cfg.config_path().with_name("skills-state.json")


def load_state() -> dict:
    try:
        return json.loads(state_path().read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(state: dict) -> None:
    state_path().parent.mkdir(parents=True, exist_ok=True)
    tmp = state_path().with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), "utf-8")
    os.replace(tmp, state_path())


@contextmanager
def lock():
    """Несколько агентов запускают bridge одновременно: синхронизирует только один."""
    path = state_path().with_suffix(".lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and time.time() - path.stat().st_mtime > 600:
        path.unlink(missing_ok=True)  # остался после аварийного завершения
    try:
        os.close(os.open(path, os.O_CREAT | os.O_EXCL))
    except FileExistsError:
        yield False
        return
    try:
        yield True
    finally:
        path.unlink(missing_ok=True)


async def download(url: str, names: list[str]) -> tuple[dict, list[str]]:
    skills, errors = {}, []
    async with Client(StreamableHttpTransport(f"{url}/mcp"), timeout=60) as client:
        for name in names:
            try:
                skills[name] = await client.read_skill(
                    f"skill://{name}/SKILL.md", cache_mode="bypass"
                )
            except Exception as error:
                errors.append(f"{name}: не скачан ({error})")
    return skills, errors


def sync(config: dict) -> list[str]:
    """Возвращает список изменений и проблем."""
    remote = cfg.fetch_skills(config["gateway_url"])
    if remote is None:
        return []
    with lock() as acquired:
        if not acquired:
            return ["синхронизация уже идёт"]
        return _apply(config, remote)


def _apply(config: dict, remote: dict) -> list[str]:
    # Имя становится именем папки, поэтому проверяется.
    wanted = {i["name"]: i["hash"] for i in remote["items"] if NAME.fullmatch(i["name"])}
    state = load_state()
    folders = targets(config)

    outdated = [
        name for name, digest in wanted.items()
        if any(
            state.get(str(t), {}).get(name) != digest or not (t / name).is_dir()
            for t in folders
            if name in state.get(str(t), {}) or not (t / name).exists()
        )
    ]
    skills, messages = asyncio.run(download(config["gateway_url"], outdated)) if outdated else ({}, [])

    for target in folders:
        owned = state.setdefault(str(target), {})  # только то, что поставили мы
        for name, digest in wanted.items():
            folder = target / name
            if folder.exists() and name not in owned:
                messages.append(f"{name}: в {target} уже есть ваш skill с этим именем, не тронут")
                continue
            if name not in skills or (owned.get(name) == digest and folder.is_dir()):
                continue
            action = "обновлён" if owned.get(name) else "добавлен"
            try:
                target.mkdir(parents=True, exist_ok=True)
                # Запись "наше" сохраняется до копирования, на случай обрыва.
                owned[name] = ""
                save_state(state)
                skills[name].to_directory(folder, overwrite=True)
                owned[name] = skill_hash(skills[name])
                messages.append(f"{name}: {action} в {target}")
            except (OSError, ValueError) as error:
                messages.append(f"{name}: не записан в {target} ({error})")

        if remote["complete"]:
            for name in [n for n in owned if n not in wanted and NAME.fullmatch(n)]:
                folder = target / name
                try:
                    if folder.is_dir() and not folder.is_symlink():
                        shutil.rmtree(folder)
                    del owned[name]
                    messages.append(f"{name}: удалён из {target}")
                except OSError as error:
                    messages.append(f"{name}: не удалён из {target} ({error})")

    if not remote["complete"]:
        messages.append("часть репозиториев на шлюзе недоступна, удаление пропущено")
    state["synced_at"] = datetime.now().isoformat(timespec="seconds")
    save_state(state)
    return messages


def status(config: dict) -> list[str]:
    try:
        remote = cfg.fetch_skills(config["gateway_url"])
    except Exception as error:
        return [f"ОШИБКА: {error}"]
    if not remote or not remote["items"]:
        return ["на шлюзе нет skills"]
    state = load_state()
    folders = targets(config)
    lines = []
    for item in remote["items"]:
        current = folders and all(
            state.get(str(t), {}).get(item["name"]) == item["hash"] for t in folders
        )
        mark = "установлен" if current else "не установлен или устарел (sync)"
        lines.append(f"{item['name']} [{item['repo']}, {item['updated_at']}]: {mark}")
    lines.append(f"последняя синхронизация: {state.get('synced_at', 'не было')}")
    return lines


def start_background() -> None:
    """Синхронизация при старте bridge и далее раз в INTERVAL секунд."""

    def loop():
        while True:
            try:
                for message in sync(cfg.load()):
                    print(f"skills: {message}", file=sys.stderr)  # stdout занят MCP
            except Exception as error:
                print(f"skills: {error}", file=sys.stderr)
            time.sleep(INTERVAL)

    threading.Thread(target=loop, daemon=True).start()
