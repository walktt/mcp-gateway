# Skills

`git repositories → gateway → company-mcp sync → agent folders`

## Add a repository

1. In GitLab, create a deploy token with the `read_repository` scope.
2. Add to `gateway/servers.yaml`:
   ```yaml
   skills:
     interval: 300
     repos:
       - name: data                  # Latin letters, digits, hyphen
         url: https://gitlab.company.local/data/skills.git
         branch: main
         path: skills
         username: gitlab+deploy-token-1
         token_env: DATA_SKILLS_TOKEN
         max_mb: 100
   ```
3. Set the token and start the gateway (PowerShell):
   ```powershell
   $env:DATA_SKILLS_TOKEN = "<token>"
   .venv\Scripts\python gateway\gateway.py
   ```

Without GitLab: `url: file:///D:/path/to/repository`, no `username` or `token_env`.

## Skill format

`<path>/<name>/SKILL.md`:

```markdown
---
name: name            # same as the folder: a-z, 0-9, hyphen
description: What it does and when to use it.
---
Instructions.
```

## Gateway rules

| Situation | Behavior |
|---|---|
| no new commit | nothing is downloaded |
| error in a skill | its previous version stays; the broken new one is not published |
| repository unreachable or larger than `max_mb` | the previous copy stays |
| duplicate names | the repository higher in the list wins |
| repository removed from the list | its copy is deleted |
| symlink in a skill | the skill is rejected |

- Copies live in `~/.mcp-gateway/skills` (`--data-dir`), latest version only, no history.
- `max_mb` is checked after the download, so the space is used temporarily anyway.
- Error reasons are printed in the gateway window.
- All gateway users see all skills. Do not connect private repositories.

## On the user's side

| What | How |
|---|---|
| update | manually: `company-mcp sync` (`setup` runs it too) |
| see the state | `company-mcp check` |
| see new skills in an agent | start a new session |

Folders: `~/.agents/skills` (Codex and Cursor), `~/.claude/skills` (Claude Code).
To change them: the `skills_targets` list in `~/.company-mcp/config.yaml` (an empty list turns copying off).

- The client changes and deletes only the skills it installed itself. Do not edit them: edits are lost.
- Your own skill with the same name is not overwritten.
- If some repositories on the gateway have never been downloaded, the client deletes nothing.

## Not verified with live agents

- Cursor also reads `~/.claude/skills`: with Claude Code plus Codex/Cursor, skills may appear twice.
- Claude Code may get skills both directly from the gateway and from the folder. If they appear twice,
  remove `~/.claude/skills` from `skills_targets`.
