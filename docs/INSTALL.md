# Клиент company-mcp

Нужен Python 3.11+. Ставится в отдельное окружение.

## Установка из папки репозитория

```powershell
python -m venv $HOME\.company-mcp\venv
& $HOME\.company-mcp\venv\Scripts\pip install .\client
& $HOME\.company-mcp\venv\Scripts\company-mcp setup
```

Linux и macOS: исполняемые файлы в `venv/bin/`.

## Установка из Nexus

Вместо `.\client`:

```powershell
& $HOME\.company-mcp\venv\Scripts\pip install company-mcp --index-url https://<nexus>/repository/<pypi-group>/simple
```

Только `--index-url`: с `--extra-index-url` может установиться чужой пакет с публичного PyPI.

## Обновление

Та же команда `pip install` с `--upgrade`, затем `company-mcp setup`.

## Публикация в Nexus

Увеличьте `version` в `client/pyproject.toml`, затем:

```powershell
pip install build twine
python -m build client
twine upload --repository-url https://<nexus>/repository/<pypi-hosted>/ client/dist/*
```

## Команды

`& $HOME\.company-mcp\venv\Scripts\company-mcp <команда>`

| Команда | Действие |
|---|---|
| `setup` | адрес шлюза, токены, настройки агентов, skills, проверка |
| `setup --reset-token <сервер>` | заменить токен |
| `enable <сервер>`, `disable <сервер>` | включить или отключить |
| `sync` | обновить skills |
| `check` | состояние серверов и skills |

`setup` про каждый новый сервер с личным токеном спрашивает `[y/N]`. При `y` открывает страницу получения
токена (если она задана на шлюзе) и ждёт ввод. `enable` и `--reset-token` открывают её сразу.

Клиент запускается только по этим командам и постоянно не работает.
`setup`, `enable` и `disable` переписывают настройки агентов; после них перезапустите агентов.
