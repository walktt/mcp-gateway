"""Skills: git-репозитории -> шлюз -> клиент. Вместо GitLab локальные репозитории."""

import asyncio
import base64
import os
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from fastmcp import Client
from fastmcp.skills import SkillsClientExtension
from fastmcp.client.transports import StreamableHttpTransport

from test_e2e import bridge_transport, save_config, serve  # добавляет пути импорта

from company_mcp import config as cfg  # noqa: E402
from company_mcp import skills_sync  # noqa: E402
from gateway import build_gateway  # noqa: E402
from skills_store import SkillStore  # noqa: E402


class Repo:
    def __init__(self, path: Path):
        self.path = path
        path.mkdir()
        self.git("init", "-q", "-b", "main")

    def git(self, *args):
        subprocess.run(
            ["git", "-C", str(self.path), "-c", "user.name=t", "-c", "user.email=t@t", *args],
            check=True, capture_output=True,
        )

    def write(self, name, body="text", description="d"):
        folder = self.path / "skills" / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: {description}\n---\n{body}\n", "utf-8"
        )

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "x")

    def config(self, name, **extra):
        return {"name": name, "url": self.path.as_uri(), "path": "skills", **extra}


@pytest.fixture
def repos(tmp_path):
    first, second = Repo(tmp_path / "first"), Repo(tmp_path / "second")
    first.write("review", "from first")
    first.write("deploy")
    first.commit()
    second.write("review", "from second")
    second.write("train")
    second.commit()
    return first, second


def make_store(tmp_path, *configs):
    store = SkillStore({"repos": list(configs)}, tmp_path / "data")
    store.refresh()
    return store


def body(store, name):
    return store.skills[name].files["SKILL.md"].decode()


def versions(tmp_path, repo):
    return [p.name for p in (tmp_path / "data" / repo).iterdir() if p.is_dir()]


def test_several_repos_first_one_wins(tmp_path, repos):
    first, second = repos
    store = make_store(tmp_path, first.config("a"), second.config("b"))
    assert set(store.skills) == {"review", "deploy", "train"}
    assert "from first" in body(store, "review") and store.complete


def test_update_keeps_one_copy_and_skips_unchanged(tmp_path, repos):
    first, _ = repos
    store = make_store(tmp_path, first.config("a"))
    before = versions(tmp_path, "a")
    store.refresh()
    assert versions(tmp_path, "a") == before  # нового коммита нет

    first.write("deploy", "new text")
    shutil.rmtree(first.path / "skills" / "review")
    first.commit()
    store.refresh()
    assert set(store.skills) == {"deploy"} and "new text" in body(store, "deploy")
    assert len(versions(tmp_path, "a")) == 1 and versions(tmp_path, "a") != before


def test_bad_skill_keeps_last_good_version(tmp_path, repos):
    first, _ = repos
    store = make_store(tmp_path, first.config("a"))
    (first.path / "skills" / "deploy" / "SKILL.md").write_text("broken", "utf-8")
    first.write("Bad_Name")
    first.write("extra")
    first.commit()
    store.refresh()
    assert set(store.skills) == {"review", "deploy", "extra"}
    assert "text" in body(store, "deploy")


def test_symlink_is_rejected(tmp_path, repos):
    first, _ = repos
    secret = tmp_path / "secret"
    secret.write_text("secret", "utf-8")
    try:
        (first.path / "skills" / "deploy" / "leak").symlink_to(secret)
    except OSError:
        pytest.skip("в Windows без прав на симлинки")
    first.commit()
    assert "deploy" not in make_store(tmp_path, first.config("a")).skills


def test_size_limit_and_unavailable_repo_keep_old_copy(tmp_path, repos):
    first, _ = repos
    config = first.config("a", max_mb=1)
    store = make_store(tmp_path, config)
    first.write("big", "x" * 2_000_000)
    first.commit()
    store.refresh()
    assert set(store.skills) == {"review", "deploy"}

    first.path.rename(tmp_path / "gone")
    store.refresh()
    assert set(store.skills) == {"review", "deploy"} and store.complete


def test_never_downloaded_repo_marks_incomplete(tmp_path, repos):
    missing = {"name": "no", "url": (tmp_path / "nowhere").as_uri()}
    store = make_store(tmp_path, repos[0].config("a"), missing)
    assert "deploy" in store.skills and not store.complete


def test_removed_repo_is_deleted_but_foreign_folder_is_not(tmp_path, repos):
    first, second = repos
    make_store(tmp_path, first.config("a"), second.config("b"))
    (tmp_path / "data" / "mine").mkdir()
    make_store(tmp_path, first.config("a"))
    assert not (tmp_path / "data" / "b").exists() and (tmp_path / "data" / "mine").exists()


def test_bridge_forwards_skills(tmp_path, repos, monkeypatch):
    url = serve(build_gateway({}, make_store(tmp_path, repos[0].config("a"))))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    save_config(tmp_path / "cfg", url, {}, monkeypatch)

    async def read():
        async with Client(
            bridge_transport(tmp_path / "cfg"), extensions=[SkillsClientExtension()]
        ) as client:
            names = [s.frontmatter.name for s in await client.list_skills()]
            skill = await client.read_skill("skill://review/SKILL.md")
            return names, skill.files["SKILL.md"].decode()

    names, text = asyncio.run(read())
    assert sorted(names) == ["deploy", "review"] and "from first" in text


def test_sync_adds_updates_removes_and_keeps_personal(tmp_path, repos, monkeypatch):
    first, _ = repos
    store = make_store(tmp_path, first.config("a"))
    url = serve(build_gateway({}, store))
    target = tmp_path / "agent"
    (target / "deploy").mkdir(parents=True)
    (target / "deploy" / "SKILL.md").write_text("personal", "utf-8")
    (target / "own").mkdir()
    monkeypatch.setenv("COMPANY_MCP_HOME", str(tmp_path / "cfg"))
    cfg.save({"gateway_url": url, "servers": {}, "skills_targets": [str(target)]})

    def sync():
        return "\n".join(skills_sync.sync(cfg.load()))

    out = sync()
    assert "review: добавлен" in out and "ваш skill" in out
    assert (target / "deploy" / "SKILL.md").read_text("utf-8") == "personal"
    assert "добавлен" not in sync()

    first.write("review", "version two")
    first.commit()
    store.refresh()
    assert "review: обновлён" in sync()
    assert "version two" in (target / "review" / "SKILL.md").read_text("utf-8")
    assert any("review" in line and "установлен" in line for line in skills_sync.status(cfg.load()))

    shutil.rmtree(first.path / "skills" / "review")
    first.commit()
    store.refresh()
    store.complete = False
    sync()
    assert (target / "review").exists()  # неполный список: не удаляем
    store.complete = True
    assert "review: удалён" in sync()
    assert not (target / "review").exists()
    assert (target / "own").exists() and (target / "deploy").exists()


def http_git_server(root: Path, username: str, token: str) -> str:
    """git http-backend с проверкой Basic-авторизации, как у GitLab."""
    expected = "Basic " + base64.b64encode(f"{username}:{token}".encode()).decode()

    class Handler(BaseHTTPRequestHandler):
        def handle_git(self):
            if self.headers.get("Authorization") != expected:
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="git"')
                self.end_headers()
                return
            url = urlsplit(self.path)
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            env = dict(
                os.environ,
                GIT_PROJECT_ROOT=str(root),
                GIT_HTTP_EXPORT_ALL="1",
                REQUEST_METHOD=self.command,
                PATH_INFO=url.path,
                QUERY_STRING=url.query,
                CONTENT_TYPE=self.headers.get("Content-Type") or "",
                CONTENT_LENGTH=str(len(body)),
                HTTP_CONTENT_ENCODING=self.headers.get("Content-Encoding") or "",
                GIT_PROTOCOL=self.headers.get("Git-Protocol") or "",
            )
            output = subprocess.run(
                ["git", "http-backend"], input=body, env=env, capture_output=True
            ).stdout
            head, _, payload = output.partition(b"\r\n\r\n")
            headers = dict(line.split(": ", 1) for line in head.decode().splitlines())
            self.send_response(int(headers.pop("Status", "200").split()[0]))
            for key, value in headers.items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(payload)

        do_GET = do_POST = handle_git

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}"


def test_private_repo_by_token(tmp_path, repos, monkeypatch, caplog):
    url = http_git_server(tmp_path, "deploy-user", "s3cret") + "/first/.git"
    config = {"name": "a", "url": url, "path": "skills",
              "username": "deploy-user", "token_env": "TEST_GIT_TOKEN"}

    monkeypatch.setenv("TEST_GIT_TOKEN", "wrong")
    assert not make_store(tmp_path, config).skills

    monkeypatch.setenv("TEST_GIT_TOKEN", "s3cret")
    store = make_store(tmp_path, config)
    assert set(store.skills) == {"review", "deploy"}
    assert "s3cret" not in caplog.text
