"""Skills из git-репозиториев: скачать, проверить, раздать по MCP."""

import base64
import hashlib
import json
import logging
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from fastmcp.skills import Skill
from fastmcp.skills.provider import SkillCatalogProvider

log = logging.getLogger("skills")
NAME = re.compile(r"[a-z0-9-]+")
DEFAULT_INTERVAL = 300
DEFAULT_MAX_MB = 100


def skill_hash(skill: Skill) -> str:
    """Меняется при изменении любого файла skill. Клиент считает так же."""
    digest = hashlib.sha256()
    for path in sorted(skill.files):
        digest.update(path.encode() + b"\0" + hashlib.sha256(skill.files[path]).digest())
    return digest.hexdigest()


def remove_tree(path: Path) -> None:
    def make_writable(func, name, _):  # git на Windows ставит "только чтение"
        os.chmod(name, stat.S_IWRITE)
        func(name)

    if path.exists():
        shutil.rmtree(path, onerror=make_writable)


def check_config(config: dict) -> None:
    names = set()
    for repo in config.get("repos") or []:
        name, url = repo.get("name", ""), repo.get("url", "")
        if not NAME.fullmatch(name) or name in names:
            raise ValueError(f"skills: имя репозитория '{name}' пустое, неверное или повторяется")
        if not url or url.startswith("-") or repo.get("branch", "main").startswith("-"):
            raise ValueError(f"skills.{name}: неверный url или branch")
        names.add(name)


def git(repo: dict, *args: str) -> str:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    if repo.get("token_env"):
        token = os.environ.get(repo["token_env"])
        if not token:
            raise RuntimeError(f"не задана переменная {repo['token_env']}")
        # Токен передаётся через окружение: его не видно в аргументах и .git/config.
        auth = base64.b64encode(f"{repo.get('username', 'oauth2')}:{token}".encode()).decode()
        env.update(
            GIT_CONFIG_COUNT="1",
            GIT_CONFIG_KEY_0=f"http.{repo['url']}.extraHeader",
            GIT_CONFIG_VALUE_0=f"Authorization: Basic {auth}",
        )
    result = subprocess.run(
        ["git", "-c", "core.autocrlf=false", *args],
        env=env, capture_output=True, text=True, errors="replace", timeout=180,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[-500:])
    return result.stdout.strip()


def skill_folders(root: Path) -> list[Path]:
    """Папки с SKILL.md, кроме скрытых и вложенных в другой skill."""
    found: list[Path] = []
    for marker in sorted(root.rglob("SKILL.md"), key=lambda p: (len(p.parts), p.as_posix())):
        folder = marker.parent
        hidden = any(part.startswith(".") for part in folder.relative_to(root).parts)
        if not hidden and not any(folder.is_relative_to(other) for other in found):
            found.append(folder)
    return found


class SkillStore:
    """Копии репозиториев: <data_dir>/<repo>/<commit>/<skill>/ и state.json."""

    def __init__(self, config: dict, data_dir: Path):
        check_config(config)
        self.repos = config.get("repos") or []
        self.interval = config.get("interval", DEFAULT_INTERVAL)
        self.data_dir = data_dir
        self.skills: dict[str, Skill] = {}
        self.items: list[dict] = []
        self.complete = not self.repos

    def _state(self, name: str) -> dict:
        try:
            return json.loads((self.data_dir / name / "state.json").read_text("utf-8"))
        except (OSError, ValueError):
            return {}

    def _update(self, repo: dict) -> None:
        home = self.data_dir / repo["name"]
        branch, path = repo.get("branch", "main"), repo.get("path", ".").strip("/") or "."
        source = f"{repo['url']}|{branch}|{path}"
        state = self._state(repo["name"])
        previous = home / state["dir"] if state.get("dir") else None

        remote = git(repo, "ls-remote", "--", repo["url"], f"refs/heads/{branch}").split()
        if not remote:
            raise RuntimeError(f"ветка {branch} не найдена")
        commit = remote[0]
        if state.get("source") == source and state.get("commit") == commit and previous.is_dir():
            return  # изменений нет, ничего не скачиваем

        home.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix="tmp-", dir=home))
        try:
            clone, ready = work / "clone", work / "ready"
            git(repo, "clone", "-q", "--depth", "1", "--single-branch", "--branch", branch,
                "--filter=blob:none", "--sparse", "--", repo["url"], str(clone))
            if path == ".":
                git(repo, "-C", str(clone), "sparse-checkout", "disable")
            else:
                git(repo, "-C", str(clone), "sparse-checkout", "set", "--", path)

            root = clone / path
            if not root.resolve().is_relative_to(clone.resolve()) or not root.is_dir():
                raise RuntimeError(f"нет папки {path}")
            size = sum(
                f.lstat().st_size for f in root.rglob("*")
                if f.is_file() and ".git" not in f.relative_to(root).parts
            )
            limit = repo.get("max_mb", DEFAULT_MAX_MB)
            if size > limit * 1024 * 1024:
                raise RuntimeError(f"размер {size // 1024 // 1024} МБ больше лимита {limit} МБ")

            ready.mkdir()
            for folder in skill_folders(root):
                target = ready / folder.name
                if target.exists():
                    log.warning("%s: повтор имени %s, пропущен", repo["name"], folder.name)
                    continue
                try:
                    Skill.from_directory(folder).to_directory(target)
                except (OSError, ValueError) as error:
                    log.error("%s: ошибка в skill %s: %s", repo["name"], folder.name, error)
                    old = previous / folder.name if previous else None
                    if old and old.is_dir():  # оставляем последнюю рабочую версию
                        shutil.copytree(old, target)

            new_dir = f"{commit[:12]}-{time.time_ns()}"
            ready.rename(home / new_dir)
            state = {
                "source": source,
                "commit": commit,
                "dir": new_dir,
                "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
            (work / "state.json").write_text(json.dumps(state), "utf-8")
            os.replace(work / "state.json", home / "state.json")
            log.info("%s: обновлён до %s", repo["name"], commit[:12])
        finally:
            remove_tree(work)

        # Оставляем только новую версию, поэтому история на диске не копится.
        for old in home.iterdir():
            if old.is_dir() and old.name != new_dir:
                remove_tree(old)

    def _load(self) -> None:
        skills, items, complete = {}, [], True
        for repo in self.repos:  # при одинаковых именах побеждает репозиторий выше в списке
            state = self._state(repo["name"])
            folder = self.data_dir / repo["name"] / state.get("dir", "-")
            if not folder.is_dir():
                complete = False
                continue
            for path in sorted(folder.iterdir()):
                try:
                    skill = Skill.from_directory(path)
                except (OSError, ValueError) as error:
                    log.error("%s: копия %s повреждена: %s", repo["name"], path.name, error)
                    complete = False
                    continue
                if skill.name in skills:
                    log.warning("%s: skill %s уже есть выше по списку", repo["name"], skill.name)
                    continue
                skills[skill.name] = skill
                items.append({
                    "name": skill.name,
                    "repo": repo["name"],
                    "hash": skill_hash(skill),
                    "updated_at": state.get("updated_at", ""),
                })
        self.skills, self.items, self.complete = skills, items, complete

    def _remove_unlisted(self) -> None:
        listed = {repo["name"] for repo in self.repos}
        if not self.data_dir.is_dir():
            return
        for home in self.data_dir.iterdir():
            # Удаляем только то, что создали сами (есть state.json).
            if home.name not in listed and (home / "state.json").is_file():
                remove_tree(home)

    def refresh(self) -> None:
        self._remove_unlisted()
        for repo in self.repos:
            try:
                self._update(repo)
            except Exception as error:  # остаётся прежняя копия
                log.error("%s: не обновлён: %s", repo["name"], error)
        self._load()

    def start(self) -> None:
        def loop():
            while True:
                time.sleep(self.interval)
                try:
                    self.refresh()
                except Exception:
                    log.exception("ошибка обновления skills")

        self.refresh()
        threading.Thread(target=loop, daemon=True).start()

    def manifest(self) -> dict:
        # complete=False: часть репозиториев недоступна, клиент не должен ничего удалять.
        return {"complete": self.complete, "items": self.items}


class StoreProvider(SkillCatalogProvider):
    """Отдаёт актуальные skills из SkillStore по расширению MCP Skills."""

    def __init__(self, store: SkillStore):
        super().__init__()
        self.store = store

    async def load_skills(self):
        return self.store.skills
