# Skills

`git-репозитории → шлюз → bridge / company-mcp sync → папки агентов`

## Добавить репозиторий

1. Создайте в GitLab deploy token с правом `read_repository`.
2. Добавьте в `gateway/servers.yaml`:
   ```yaml
   skills:
     interval: 300
     repos:
       - name: data                  # латиница, цифры, дефис
         url: https://gitlab.company.local/data/skills.git
         branch: main
         path: skills
         username: gitlab+deploy-token-1
         token_env: DATA_SKILLS_TOKEN
         max_mb: 100
   ```
3. Задайте токен и запустите шлюз (PowerShell):
   ```powershell
   $env:DATA_SKILLS_TOKEN = "<токен>"
   .venv\Scripts\python gateway\gateway.py
   ```

Без GitLab: `url: file:///D:/путь/к/репозиторию`, без `username` и `token_env`.

## Формат skill

`<path>/<имя>/SKILL.md`:

```markdown
---
name: имя            # совпадает с папкой: a-z, 0-9, дефис
description: Что делает и когда применять.
---
Инструкции.
```

## Правила шлюза

| Ситуация | Поведение |
|---|---|
| нет нового коммита | ничего не скачивается |
| ошибка в skill | остаётся его прошлая версия; нового с ошибкой нет |
| репозиторий недоступен или больше `max_mb` | остаётся прошлая копия |
| одинаковые имена | берётся репозиторий выше в списке |
| репозиторий убран из списка | его копия удаляется |
| симлинк в skill | skill отклоняется |

- Копии лежат в `~/.mcp-gateway/skills` (ключ `--data-dir`), только последняя версия, без истории.
- `max_mb` проверяется после скачивания: временно место всё равно занимается.
- Причины ошибок пишутся в окно шлюза.
- Все пользователи шлюза видят все skills. Не подключайте закрытые репозитории.

## У пользователя

| Что | Как |
|---|---|
| обновление | при старте агента и каждые 5 минут |
| обновить сейчас | `company-mcp sync` |
| посмотреть состояние | `company-mcp check` |
| увидеть новое в агенте | начните новую сессию |

Папки: `~/.agents/skills` (Codex и Cursor), `~/.claude/skills` (Claude Code).
Изменить: в `~/.company-mcp/config.yaml` список `skills_targets` (пустой список отключает копирование).

- Клиент меняет и удаляет только те skills, которые поставил сам. Не редактируйте их: правки пропадут.
- Ваш skill с таким же именем не перезаписывается.
- Если часть репозиториев на шлюзе ни разу не скачалась, клиент ничего не удаляет.

## Не проверено на живых агентах

- Cursor читает и `~/.claude/skills`: при Claude Code вместе с Codex/Cursor skills могут задвоиться.
- Claude Code может получать skills и напрямую через MCP, и из папки. Если задвоились,
  уберите `~/.claude/skills` из `skills_targets`.
