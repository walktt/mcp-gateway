# Токены и подключение

`company-mcp setup` делает всё сам. Ниже то же вручную.

## ~/.company-mcp/config.yaml

```yaml
gateway_url: http://127.0.0.1:8000
servers:
  deepwiki: {enabled: true}
  omd: {enabled: true, token: "<личный токен>"}
  airflow: {enabled: false}      # отказ: не показывается и не напоминает
```

- Новый сервер без токена появляется сам.
- Новый сервер с токеном: шлюз показывает инструмент `company_mcp_status`, выполните `setup`.
- Токен вводите только в `setup` или `enable`, не в чате.
- Страницу получения токена задаёт `token_url` в `gateway/servers.yaml`.
- При смене адреса шлюза токены забываются.

## Заголовки

| Заголовок | Значение |
|---|---|
| `X-<сервер>-Token` | ваш токен; только для включённых серверов |
| `X-Disabled-Servers` | отключённые серверы через запятую |

## Агенты

Claude Code, `~/.claude.json` (перед изменением закройте Claude Code):
```json
{"mcpServers": {"company": {"type": "http", "url": "http://127.0.0.1:8000/mcp",
  "headers": {"X-omd-Token": "<токен>"}}}}
```

Codex, `~/.codex/config.toml`:
```toml
[mcp_servers.company]
url = "http://127.0.0.1:8000/mcp"
http_headers = { "X-omd-Token" = "<токен>" }
```

Cursor, `~/.cursor/mcp.json`:
```json
{"mcpServers": {"company": {"url": "http://127.0.0.1:8000/mcp",
  "headers": {"X-omd-Token": "<токен>"}}}}
```

`setup` перед изменением сохраняет копию `<файл>.bak-<дата>`. В настройках и копиях лежат токены:
не публикуйте эти файлы.

## Если не работает

| Проблема | Что сделать |
|---|---|
| любая | `company-mcp check` |
| шлюз недоступен | открыть http://127.0.0.1:8000/manifest |
| корпоративный прокси | агентам `NO_PROXY=127.0.0.1,localhost`, шлюзу `HTTPS_PROXY` |
| `mcp.json` с комментариями | добавить запись вручную |
| `check` ok, а вызов падает | проверить токен: список инструментов может отдаваться без него |
