# Установка клиента company-mcp

Нужен Python 3.10+. Клиент ставится в отдельное окружение, чтобы не мешать зависимостям проектов.

## Одним действием

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

## Вручную из папки репозитория

```powershell
python -m venv $HOME\.company-mcp\venv
& $HOME\.company-mcp\venv\Scripts\pip install .\client
& $HOME\.company-mcp\venv\Scripts\company-mcp setup
```

Linux и macOS: те же шаги, исполняемые файлы лежат в `venv/bin/`.

## Из Nexus (после публикации)

```powershell
python -m venv $HOME\.company-mcp\venv
& $HOME\.company-mcp\venv\Scripts\pip install company-mcp --index-url https://<nexus>/repository/<pypi-group>/simple
& $HOME\.company-mcp\venv\Scripts\company-mcp setup
```

Указывайте `--index-url`, а не `--extra-index-url`: иначе pip может взять пакет с тем же именем
с публичного PyPI. `<pypi-group>` должен объединять внутренний репозиторий и прокси PyPI.

## Публикация в Nexus (для сопровождающих)

```powershell
pip install build twine
python -m build client
twine upload --repository-url https://<nexus>/repository/<pypi-hosted>/ client/dist/*
```

Перед каждой публикацией увеличивайте `version` в `client/pyproject.toml`.

## Обновление

Повторите `pip install` с ключом `--upgrade` (из папки репозитория достаточно запустить `install.ps1`
после увеличения версии).

## Команды

Полный путь: `& $HOME\.company-mcp\venv\Scripts\company-mcp <команда>`

| Команда | Действие |
|---|---|
| `setup` | адрес шлюза, новые серверы и токены, подключение агентов, проверка |
| `setup --reset-token <сервер>` | заменить токен |
| `enable <сервер>` / `disable <сервер>` | включить или отключить сервер |
| `check` | состояние серверов |
| `bridge` | запускается агентом |

Удалить `~/.company-mcp/venv` или переместить его нельзя без повторного `setup`:
в настройках агентов записан полный путь к Python из этого окружения.
